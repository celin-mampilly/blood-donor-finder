"""Hospital-to-hospital blood stock enquiries.

A hospital asks nearby approved hospitals whether they hold a blood group. Each of them
answers "Available (N units)" or "Not available". The asking hospital sees the answers.
A hospital's phone number is only shown to the other side once it has said it has stock."""
from datetime import datetime, timezone
from typing import Literal, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..config import settings
from ..database import get_db
from ..geo import bounding_box, haversine_km
from ..mailer import send_stock_enquiry, send_stock_reply
from ..models import Hospital, StockEnquiry, StockReply, User
from ..schemas import BLOOD_GROUPS
from ..security import require_role
from .hospitals import get_hospital, require_location

router = APIRouter(prefix="/stock", tags=["stock"])

RADIUS = settings.stock_radius_km


class EnquiryCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    blood_group: str
    units_needed: int = Field(ge=1, le=20)
    note: Optional[str] = Field(default=None, max_length=300)

    @field_validator("blood_group")
    @classmethod
    def valid_group(cls, value: str) -> str:
        if value not in BLOOD_GROUPS:
            raise ValueError("Enter a valid blood group.")
        return value


class ReplyIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    status: Literal["Available", "Unavailable"]
    units_available: Optional[int] = Field(default=None, ge=1, le=1000)
    message: Optional[str] = Field(default=None, max_length=300)

    @model_validator(mode="after")
    def check(self):
        if self.status == "Available" and self.units_available is None:
            raise ValueError("Enter how many units you have.")
        if self.status == "Unavailable":
            self.units_available = None
        return self


class ReplyOut(BaseModel):
    hospital: str
    city: str
    distance_km: Optional[float] = None
    status: str  # Pending | Available | Unavailable
    units_available: Optional[int] = None
    message: Optional[str] = None
    phone: Optional[str] = None  # only when status is Available
    replied_at: Optional[datetime] = None


class SentOut(BaseModel):
    id: int
    blood_group: str
    units_needed: int
    note: Optional[str] = None
    radius_km: float
    status: str
    created_at: Optional[datetime] = None
    contacted: int
    available: int
    replies: list[ReplyOut]


class ReceivedOut(BaseModel):
    id: int  # the enquiry id
    hospital: str  # who is asking
    city: str
    distance_km: Optional[float] = None
    blood_group: str
    units_needed: int
    note: Optional[str] = None
    created_at: Optional[datetime] = None
    enquiry_status: str
    my_status: str
    my_units: Optional[int] = None
    my_message: Optional[str] = None
    asker_phone: Optional[str] = None  # only after you answered Available


def distance_between(a: Hospital, b: Hospital) -> Optional[float]:
    if None in (a.latitude, a.longitude, b.latitude, b.longitude):
        return None
    return round(haversine_km(a.latitude, a.longitude, b.latitude, b.longitude), 1)


def sent_out(enquiry: StockEnquiry, asker: Hospital, rows: list) -> SentOut:
    """rows: list of (StockReply, Hospital) for this enquiry."""
    replies = []
    for reply, h in rows:
        replies.append(ReplyOut(
            hospital=h.hospital_name,
            city=h.city,
            distance_km=distance_between(asker, h),
            status=reply.status,
            units_available=reply.units_available,
            message=reply.message,
            phone=h.phone if reply.status == "Available" else None,
            replied_at=reply.replied_at,
        ))
    order = {"Available": 0, "Pending": 1, "Unavailable": 2}
    replies.sort(key=lambda r: (order.get(r.status, 3), r.distance_km if r.distance_km is not None else 999))
    return SentOut(
        id=enquiry.id, blood_group=enquiry.blood_group, units_needed=enquiry.units_needed,
        note=enquiry.note, radius_km=enquiry.radius_km, status=enquiry.status,
        created_at=enquiry.created_at, contacted=len(replies),
        available=sum(1 for r in replies if r.status == "Available"), replies=replies,
    )


def received_out(enquiry: StockEnquiry, reply: StockReply, asker: Hospital, me: Hospital) -> ReceivedOut:
    return ReceivedOut(
        id=enquiry.id, hospital=asker.hospital_name, city=asker.city,
        distance_km=distance_between(me, asker), blood_group=enquiry.blood_group,
        units_needed=enquiry.units_needed, note=enquiry.note, created_at=enquiry.created_at,
        enquiry_status=enquiry.status, my_status=reply.status, my_units=reply.units_available,
        my_message=reply.message,
        asker_phone=asker.phone if reply.status == "Available" else None,
    )


@router.post("/enquiries", response_model=SentOut, status_code=status.HTTP_201_CREATED)
def create_enquiry(
    data: EnquiryCreate,
    background: BackgroundTasks,
    user: User = Depends(require_role("hospital")),
    db: Session = Depends(get_db),
):
    hospital = get_hospital(db, user)
    if not user.is_approved:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Your hospital account is waiting for admin approval.")
    require_location(db, hospital)

    min_lat, max_lat, min_lon, max_lon = bounding_box(hospital.latitude, hospital.longitude, RADIUS)
    candidates = (
        db.query(Hospital, User)
        .join(User, User.id == Hospital.user_id)
        .filter(
            Hospital.id != hospital.id,
            User.is_approved.is_(True),
            User.is_active.is_(True),
            Hospital.latitude.between(min_lat, max_lat),
            Hospital.longitude.between(min_lon, max_lon),
        )
        .all()
    )
    near = []
    for h, u in candidates:
        d = haversine_km(hospital.latitude, hospital.longitude, h.latitude, h.longitude)
        if d <= RADIUS:
            near.append((h, u, d))

    enquiry = StockEnquiry(
        hospital_id=hospital.id, blood_group=data.blood_group, units_needed=data.units_needed,
        note=data.note or None, radius_km=RADIUS, status="Open",
    )
    db.add(enquiry)
    db.flush()
    for h, _u, _d in near:
        db.add(StockReply(enquiry_id=enquiry.id, hospital_id=h.id, status="Pending"))
    db.commit()
    db.refresh(enquiry)

    link = f"{settings.frontend_url.rstrip('/')}/hospital/stock"
    for h, u, d in near:
        background.add_task(
            send_stock_enquiry, u.email, hospital.hospital_name, data.blood_group,
            data.units_needed, round(d, 1), data.note, link,
        )

    rows = (
        db.query(StockReply, Hospital)
        .join(Hospital, Hospital.id == StockReply.hospital_id)
        .filter(StockReply.enquiry_id == enquiry.id)
        .all()
    )
    return sent_out(enquiry, hospital, rows)


@router.get("/enquiries/sent", response_model=list[SentOut])
def my_enquiries(user: User = Depends(require_role("hospital")), db: Session = Depends(get_db)):
    hospital = get_hospital(db, user)
    enquiries = (
        db.query(StockEnquiry)
        .filter(StockEnquiry.hospital_id == hospital.id)
        .order_by(StockEnquiry.created_at.desc(), StockEnquiry.id.desc())
        .limit(30)
        .all()
    )
    by_enquiry: dict[int, list] = {e.id: [] for e in enquiries}
    if enquiries:
        rows = (
            db.query(StockReply, Hospital)
            .join(Hospital, Hospital.id == StockReply.hospital_id)
            .filter(StockReply.enquiry_id.in_(list(by_enquiry)))
            .all()
        )
        for reply, h in rows:
            by_enquiry[reply.enquiry_id].append((reply, h))
    return [sent_out(e, hospital, by_enquiry[e.id]) for e in enquiries]


@router.get("/enquiries/received", response_model=list[ReceivedOut])
def received_enquiries(user: User = Depends(require_role("hospital")), db: Session = Depends(get_db)):
    me = get_hospital(db, user)
    rows = (
        db.query(StockReply, StockEnquiry, Hospital)
        .join(StockEnquiry, StockEnquiry.id == StockReply.enquiry_id)
        .join(Hospital, Hospital.id == StockEnquiry.hospital_id)
        .filter(StockReply.hospital_id == me.id)
        .order_by(StockEnquiry.created_at.desc(), StockEnquiry.id.desc())
        .limit(30)
        .all()
    )
    return [received_out(e, r, asker, me) for r, e, asker in rows]


@router.get("/pending-count")
def pending_count(user: User = Depends(require_role("hospital")), db: Session = Depends(get_db)):
    """How many open enquiries are waiting for this hospital's answer (for the sidebar badge)."""
    me = get_hospital(db, user)
    count = (
        db.query(func.count(StockReply.id))
        .join(StockEnquiry, StockEnquiry.id == StockReply.enquiry_id)
        .filter(
            StockReply.hospital_id == me.id,
            StockReply.status == "Pending",
            StockEnquiry.status == "Open",
        )
        .scalar()
        or 0
    )
    return {"pending": count}


@router.post("/enquiries/{enquiry_id}/reply", response_model=ReceivedOut)
def reply_to_enquiry(
    enquiry_id: int,
    data: ReplyIn,
    background: BackgroundTasks,
    user: User = Depends(require_role("hospital")),
    db: Session = Depends(get_db),
):
    me = get_hospital(db, user)
    row = (
        db.query(StockReply, StockEnquiry, Hospital)
        .join(StockEnquiry, StockEnquiry.id == StockReply.enquiry_id)
        .join(Hospital, Hospital.id == StockEnquiry.hospital_id)
        .filter(StockReply.enquiry_id == enquiry_id, StockReply.hospital_id == me.id)
        .first()
    )
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Enquiry not found.")
    reply, enquiry, asker = row
    if enquiry.status != "Open":
        raise HTTPException(status.HTTP_409_CONFLICT, "This enquiry has been closed.")

    reply.status = data.status
    reply.units_available = data.units_available
    reply.message = data.message or None
    reply.replied_at = datetime.now(timezone.utc)
    db.commit()

    asker_user = db.get(User, asker.user_id)
    if asker_user is not None:
        link = f"{settings.frontend_url.rstrip('/')}/hospital/stock"
        background.add_task(
            send_stock_reply, asker_user.email, me.hospital_name, enquiry.blood_group,
            data.status, data.units_available, link,
        )
    return received_out(enquiry, reply, asker, me)


@router.post("/enquiries/{enquiry_id}/close", response_model=SentOut)
def close_enquiry(
    enquiry_id: int,
    user: User = Depends(require_role("hospital")),
    db: Session = Depends(get_db),
):
    hospital = get_hospital(db, user)
    enquiry = (
        db.query(StockEnquiry)
        .filter(StockEnquiry.id == enquiry_id, StockEnquiry.hospital_id == hospital.id)
        .first()
    )
    if enquiry is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Enquiry not found.")
    enquiry.status = "Closed"
    db.commit()
    rows = (
        db.query(StockReply, Hospital)
        .join(Hospital, Hospital.id == StockReply.hospital_id)
        .filter(StockReply.enquiry_id == enquiry.id)
        .all()
    )
    return sent_out(enquiry, hospital, rows)