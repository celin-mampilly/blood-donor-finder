"""Alerts for the admin, created automatically when a request stays unfilled (see escalation.py)."""
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import AdminAlert, BloodRequest, Hospital, User
from ..security import require_role

router = APIRouter(prefix="/admin/alerts", tags=["admin"])


class AlertOut(BaseModel):
    id: int
    kind: str
    message: str
    is_read: bool
    created_at: Optional[datetime] = None
    request_id: Optional[int] = None
    hospital: Optional[str] = None
    blood_group: Optional[str] = None
    request_status: Optional[str] = None  # what the request is now (it may have been filled since)


def to_out(alert: AdminAlert, req: Optional[BloodRequest], hosp: Optional[Hospital]) -> AlertOut:
    return AlertOut(
        id=alert.id, kind=alert.kind, message=alert.message, is_read=bool(alert.is_read),
        created_at=alert.created_at, request_id=alert.request_id,
        hospital=hosp.hospital_name if hosp else None,
        blood_group=req.blood_group if req else None,
        request_status=req.status if req else None,
    )


@router.get("", response_model=list[AlertOut])
def list_alerts(
    unread_only: bool = False,
    user: User = Depends(require_role("admin")),
    db: Session = Depends(get_db),
):
    q = (
        db.query(AdminAlert, BloodRequest, Hospital)
        .outerjoin(BloodRequest, BloodRequest.id == AdminAlert.request_id)
        .outerjoin(Hospital, Hospital.id == BloodRequest.hospital_id)
    )
    if unread_only:
        q = q.filter(AdminAlert.is_read.is_(False))
    rows = q.order_by(AdminAlert.created_at.desc(), AdminAlert.id.desc()).limit(100).all()
    return [to_out(a, r, h) for a, r, h in rows]


@router.get("/count")
def unread_count(user: User = Depends(require_role("admin")), db: Session = Depends(get_db)):
    n = db.query(func.count(AdminAlert.id)).filter(AdminAlert.is_read.is_(False)).scalar() or 0
    return {"unread": n}


@router.post("/read-all")
def mark_all_read(user: User = Depends(require_role("admin")), db: Session = Depends(get_db)):
    db.query(AdminAlert).filter(AdminAlert.is_read.is_(False)).update(
        {AdminAlert.is_read: True}, synchronize_session=False
    )
    db.commit()
    return {"unread": 0}


@router.post("/{alert_id}/read", response_model=AlertOut)
def mark_read(alert_id: int, user: User = Depends(require_role("admin")), db: Session = Depends(get_db)):
    alert = db.get(AdminAlert, alert_id)
    if alert is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Alert not found.")
    alert.is_read = True
    db.commit()
    req = db.get(BloodRequest, alert.request_id) if alert.request_id else None
    hosp = db.get(Hospital, req.hospital_id) if req else None
    return to_out(alert, req, hosp)