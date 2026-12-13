from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..expiry import expire_old_requests
from ..geo import (
    RADIUS_KM,
    UNAVAILABLE_MESSAGE,
    GeocodingUnavailable,
    ensure_hospital_location,
    locate_address,
)
from ..models import BloodRequest, Hospital, RequestResponse, User
from ..schemas import PHONE_RE
from ..security import require_role

router = APIRouter(prefix="/hospitals", tags=["hospitals"])

ADDRESS_NOT_FOUND = (
    "We couldn't find that address on the map. Add the street, area and PIN code, "
    "check the spelling, and try again."
)


class HospitalOut(BaseModel):
    id: int
    hospital_name: str
    city: str
    address: Optional[str] = None
    phone: Optional[str] = None
    license_no: Optional[str] = None
    email: str
    is_approved: bool
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    location_found: bool = False
    location_label: Optional[str] = None  # what the map matched; only filled right after a save
    match_radius_km: float = RADIUS_KM


class HospitalUpdate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    city: str = Field(min_length=2, max_length=100)
    address: str = Field(min_length=5, max_length=300)
    phone: str

    @field_validator("phone")
    @classmethod
    def check_phone(cls, value: str) -> str:
        if not PHONE_RE.match(value):
            raise ValueError("Enter a valid phone number.")
        return value


class SummaryOut(BaseModel):
    active_requests: int
    donors_accepted: int
    requests_fulfilled: int


def get_hospital(db: Session, user: User) -> Hospital:
    hospital = db.query(Hospital).filter(Hospital.user_id == user.id).first()
    if hospital is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Hospital profile not found.")
    return hospital


def require_location(db: Session, hospital: Hospital) -> None:
    """Call before creating a blood request. Raises a clear error unless the hospital has real
    coordinates (looking the address up once if they are missing). Never guesses the city centre."""
    try:
        found = ensure_hospital_location(db, hospital)
    except GeocodingUnavailable:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, UNAVAILABLE_MESSAGE)
    if not found:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "We couldn't find your hospital on the map, so we can't match donors yet. "
            "Open Hospital profile, correct your address and save, then try again.",
        )


def hospital_out(h: Hospital, user: User, label: Optional[str] = None) -> HospitalOut:
    return HospitalOut(
        id=h.id,
        hospital_name=h.hospital_name,
        city=h.city,
        address=h.address,
        phone=h.phone,
        license_no=h.license_no,
        email=user.email,
        is_approved=bool(user.is_approved),
        latitude=h.latitude,
        longitude=h.longitude,
        location_found=h.latitude is not None and h.longitude is not None,
        location_label=label,
    )


@router.get("/me", response_model=HospitalOut)
def read_me(user: User = Depends(require_role("hospital")), db: Session = Depends(get_db)):
    return hospital_out(get_hospital(db, user), user)


@router.put("/me", response_model=HospitalOut)
def update_me(
    data: HospitalUpdate,
    user: User = Depends(require_role("hospital")),
    db: Session = Depends(get_db),
):
    """Correct the address, city or phone. The address is looked up on the map again when it
    changed (or when no location is saved yet); if it can't be found nothing is saved."""
    h = get_hospital(db, user)
    label = None
    changed = data.address != (h.address or "") or data.city != h.city
    if changed or h.latitude is None or h.longitude is None:
        try:
            place = locate_address(data.address, data.city)
        except GeocodingUnavailable:
            raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, UNAVAILABLE_MESSAGE)
        if place is None:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, ADDRESS_NOT_FOUND)
        h.latitude, h.longitude = place.latitude, place.longitude
        label = place.label

    h.city = data.city
    h.address = data.address
    h.phone = data.phone
    db.commit()
    return hospital_out(h, user, label)


@router.get("/me/summary", response_model=SummaryOut)
def read_summary(user: User = Depends(require_role("hospital")), db: Session = Depends(get_db)):
    expire_old_requests(db)
    h = get_hospital(db, user)

    def count_requests(request_status: str) -> int:
        return (
            db.query(func.count(BloodRequest.id))
            .filter(BloodRequest.hospital_id == h.id, BloodRequest.status == request_status)
            .scalar()
            or 0
        )

    my_request_ids = select(BloodRequest.id).where(BloodRequest.hospital_id == h.id)
    accepted = (
        db.query(func.count(RequestResponse.id))
        .filter(
            RequestResponse.request_id.in_(my_request_ids),
            RequestResponse.status.in_(["Accepted", "Donated"]),
        )
        .scalar()
        or 0
    )
    return SummaryOut(
        active_requests=count_requests("Open"),
        donors_accepted=accepted,
        requests_fulfilled=count_requests("Fulfilled"),
    )