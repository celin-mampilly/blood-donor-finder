import logging
import threading
from datetime import date, datetime, timedelta, timezone
from typing import Optional

from sqlalchemy import or_
from sqlalchemy.orm import Session

from .config import settings
from .geo import RADIUS_KM, GeocodingUnavailable, bounding_box, ensure_hospital_location, haversine_km
from .mailer import send_request_alert
from .models import BloodRequest, Donor, Hospital, RequestResponse, User
from .security import create_respond_token

log = logging.getLogger(__name__)

DONATION_GAP_DAYS = 90
# RADIUS_KM is imported from geo.py (MATCH_RADIUS_KM in .env) so requests and camps always agree.
# A request can carry its own wider radius once escalation has widened the search.
MAX_EMAIL_ALERTS = 50  # safety cap: never email more than this many donors per request

# Indian Standard Time, as a fixed offset (no extra tz database needed on Windows)
IST = timezone(timedelta(hours=5, minutes=30))

# patient blood group -> donor groups that can give to them
CAN_RECEIVE_FROM = {
    "A+": ["A+", "A-", "O+", "O-"],
    "A-": ["A-", "O-"],
    "B+": ["B+", "B-", "O+", "O-"],
    "B-": ["B-", "O-"],
    "AB+": ["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"],
    "AB-": ["A-", "B-", "AB-", "O-"],
    "O+": ["O+", "O-"],
    "O-": ["O-"],
}


def request_radius(req: BloodRequest) -> float:
    """The radius this request currently searches (wider after escalation)."""
    return req.search_radius_km or RADIUS_KM


def find_eligible_donors(
    db: Session,
    req: BloodRequest,
    radius_km: Optional[float] = None,
    skip_notified: bool = False,
) -> list[Donor]:
    """Donors who can give to this request and live within the radius of the hospital.
    skip_notified leaves out donors who already have a response row for this request."""
    radius = radius_km or request_radius(req)
    hospital = db.get(Hospital, req.hospital_id)
    if hospital is None:
        log.warning("Request %s: hospital %s not found, nobody notified", req.id, req.hospital_id)
        return []
    try:
        located = ensure_hospital_location(db, hospital)
    except GeocodingUnavailable:
        log.warning("Request %s: address lookup is unavailable, nobody notified", req.id)
        return []
    if not located:
        log.warning(
            "Request %s: hospital %s has no location (address not found), nobody notified. "
            "The hospital should correct its address in Hospital profile.",
            req.id, hospital.id,
        )
        return []

    if req.exact_match_only:
        allowed = [req.blood_group]
    else:
        allowed = CAN_RECEIVE_FROM.get(req.blood_group, [req.blood_group])

    cutoff = date.today() - timedelta(days=DONATION_GAP_DAYS)
    base = (
        db.query(Donor)
        .join(User, User.id == Donor.user_id)
        .filter(
            Donor.blood_group.in_(allowed),
            Donor.is_available.is_(True),
            User.is_active.is_(True),
            or_(Donor.last_donation_date.is_(None), Donor.last_donation_date <= cutoff),
        )
    )
    if skip_notified:
        already = db.query(RequestResponse.donor_id).filter(RequestResponse.request_id == req.id)
        base = base.filter(~Donor.id.in_(already))

    # Donors who would match on everything else but have no saved location
    skipped = base.filter(or_(Donor.latitude.is_(None), Donor.longitude.is_(None))).count()

    # Cheap square filter in SQL first, then the exact circle
    min_lat, max_lat, min_lon, max_lon = bounding_box(hospital.latitude, hospital.longitude, radius)
    nearby = base.filter(
        Donor.latitude.between(min_lat, max_lat),
        Donor.longitude.between(min_lon, max_lon),
    ).all()
    matched = [
        d for d in nearby
        if haversine_km(hospital.latitude, hospital.longitude, d.latitude, d.longitude) <= radius
    ]
    log.info(
        "Request %s: %s donors within %g km; %s otherwise-eligible donors skipped (no area saved)",
        req.id, len(matched), radius, skipped,
    )
    return matched


def _format_needed_by(dt) -> str:
    """required_by is stored in UTC. Show it to donors in Indian Standard Time."""
    if dt is None:
        return "as soon as possible"
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(IST).strftime("%d %b %Y, %I:%M %p IST")


def send_alerts(alerts: list[dict]) -> None:
    """Send the prepared emails one by one. Callers run this off the request path."""
    sent = 0
    for alert in alerts:
        try:
            if send_request_alert(**alert):
                sent += 1
        except Exception:
            log.exception("Alert email failed for a donor")
    log.info("Donor alert emails: %s sent out of %s", sent, len(alerts))


def _build_alerts(
    db: Session,
    req: BloodRequest,
    recipients: list[tuple[Donor, int]],
    reminder: bool = False,
) -> list[dict]:
    """Plain-value email jobs for (donor, response id) pairs. Only donors who left
    'Email notifications' on get one. Returns plain data so a background thread never
    touches database objects."""
    emailable = [(d, rid) for d, rid in recipients if d.email_notifications is not False][:MAX_EMAIL_ALERTS]
    if not emailable:
        return []

    hospital = db.get(Hospital, req.hospital_id)
    hospital_name = hospital.hospital_name if hospital else "A hospital"
    base_url = (settings.frontend_url or "http://localhost:5173").rstrip("/")
    link = f"{base_url}/donor/requests"
    needed_by = _format_needed_by(req.required_by)

    users = {
        u.id: u
        for u in db.query(User).filter(User.id.in_([d.user_id for d, _ in emailable])).all()
    }
    alerts = []
    for donor, response_id in emailable:
        u = users.get(donor.user_id)
        if u is None:
            continue
        # a personal, signed link for this donor's answer (see routers/respond.py)
        token = create_respond_token(response_id, req.required_by)
        respond_url = f"{base_url}/respond?token={token}"
        alerts.append({
            "to": u.email,
            "name": u.name,
            "hospital_name": hospital_name,
            "blood_group": req.blood_group,
            "units": req.units_needed,
            "city": req.city,
            "urgency": req.urgency,
            "needed_by": needed_by,
            "link": link,
            "accept_link": f"{respond_url}&action=accept",
            "decline_link": f"{respond_url}&action=decline",
            "reminder": reminder,
        })
    return alerts


def notify_donors(db: Session, req: BloodRequest) -> int:
    """Create a 'Notified' response row for every eligible donor within the radius,
    then email those who have email notifications on. Every notified donor still sees
    the request in the app. Returns the number of donors notified."""
    donors = find_eligible_donors(db, req)
    now = datetime.now(timezone.utc)

    rows = []
    for donor in donors:
        response = RequestResponse(request_id=req.id, donor_id=donor.id, status="Notified", notified_at=now)
        db.add(response)
        rows.append((donor, response))
    db.flush()  # gives every new row its id, which the email links need
    alerts = _build_alerts(db, req, [(d, r.id) for d, r in rows])
    db.commit()

    if alerts:
        threading.Thread(target=send_alerts, args=(alerts,), daemon=True).start()
    return len(donors)


# ------------------------------------------------------------------ used by escalation.py
# These two do NOT commit: the caller commits, then sends the returned emails.

def notify_new_donors(db: Session, req: BloodRequest, radius_km: float) -> tuple[int, list[dict]]:
    """Widen the search: add donors inside radius_km who were not notified before."""
    donors = find_eligible_donors(db, req, radius_km=radius_km, skip_notified=True)
    now = datetime.now(timezone.utc)
    rows = []
    for donor in donors:
        response = RequestResponse(request_id=req.id, donor_id=donor.id, status="Notified", notified_at=now)
        db.add(response)
        rows.append((donor, response))
    db.flush()
    return len(donors), _build_alerts(db, req, [(d, r.id) for d, r in rows])


def reminder_alerts(db: Session, req: BloodRequest) -> tuple[int, list[dict]]:
    """Reminder emails for donors who were notified but have not answered."""
    rows = (
        db.query(RequestResponse, Donor)
        .join(Donor, Donor.id == RequestResponse.donor_id)
        .join(User, User.id == Donor.user_id)
        .filter(
            RequestResponse.request_id == req.id,
            RequestResponse.status == "Notified",
            User.is_active.is_(True),
        )
        .all()
    )
    recipients = [(donor, resp.id) for resp, donor in rows]
    return len(recipients), _build_alerts(db, req, recipients, reminder=True)