"""Admin planning numbers: donors against blood requests, per blood group and city.
Admin only. Returns counts only, never personal details."""
from datetime import date, datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import or_
from sqlalchemy.orm import Session

from ..analytics import build_supply_demand
from ..database import get_db
from ..expiry import expire_old_requests
from ..matching import DONATION_GAP_DAYS
from ..models import BloodRequest, Donor, User
from ..security import require_role

router = APIRouter(prefix="/admin/analytics", tags=["analytics"])


class SupplyDemandRow(BaseModel):
    city: str
    blood_group: str
    donors_registered: int
    donors_eligible: int  # available, active, and at least 90 days since the last donation
    open_requests: int
    units_needed: int  # still needed on open requests
    requests_30d: int  # requests posted in the last 30 days (any status)
    shortage: int  # units needed minus eligible donors, never below 0
    status: Literal["shortage", "balanced", "watch", "no_demand"]


class SupplyDemandOut(BaseModel):
    generated_at: datetime
    cities: list[str]
    rows: list[SupplyDemandRow]  # one row per city and blood group
    groups: list[SupplyDemandRow]  # one row per blood group across all cities


@router.get("/supply-demand", response_model=SupplyDemandOut)
def supply_demand(user: User = Depends(require_role("admin")), db: Session = Depends(get_db)):
    expire_old_requests(db)
    now = datetime.now(timezone.utc)
    since = now - timedelta(days=30)

    donors = (
        db.query(Donor.blood_group, Donor.city, Donor.is_available, Donor.last_donation_date)
        .join(User, User.id == Donor.user_id)
        .filter(User.is_active.is_(True))
        .all()
    )
    requests = (
        db.query(
            BloodRequest.blood_group, BloodRequest.city, BloodRequest.units_needed,
            BloodRequest.units_fulfilled, BloodRequest.status, BloodRequest.created_at,
        )
        .filter(or_(BloodRequest.status == "Open", BloodRequest.created_at >= since))
        .all()
    )

    result = build_supply_demand(donors, requests, date.today(), since, DONATION_GAP_DAYS)
    return {"generated_at": now, **result}
