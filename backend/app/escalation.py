"""Automatic escalation of blood requests that nobody has filled.

A background loop (started in main.py) looks at every open request once a minute. A request
climbs one step at a time when it has waited long enough and still has free slots:

  level 1  remind the donors who were notified but never answered
  level 2  widen the search (default radius x2) and notify the new donors
  level 3  widen to the maximum radius, notify the new donors and alert the admin

How long a request waits depends on its urgency (minutes since it was posted):

            level 1   level 2   level 3
  Critical     15        30        45
  Urgent       30        60        90
  Normal       60       120       180

ESCALATION_TIME_SCALE in .env multiplies these (0.1 makes a demo ten times faster).
Each step happens once per request. The request row is locked while a step runs, so two
server processes can never escalate the same request twice.
"""
import asyncio
import logging
from datetime import datetime, timezone

from sqlalchemy import func

from .config import settings
from .database import SessionLocal
from .expiry import expire_old_requests
from .geo import RADIUS_KM, GeocodingUnavailable, ensure_hospital_location
from .mailer import send_admin_alert
from .matching import notify_new_donors, reminder_alerts, request_radius, send_alerts
from .models import AdminAlert, BloodRequest, Hospital, RequestResponse

log = logging.getLogger(__name__)

DELAYS_MINUTES = {
    "Critical": (15, 30, 45),
    "Urgent": (30, 60, 90),
    "Normal": (60, 120, 180),
}
MAX_LEVEL = 3


def radius_for_level(level: int, base: float) -> float:
    """Search radius after reaching this level (levels 2 and 3 widen it)."""
    top = max(settings.escalation_max_radius_km, base)
    if level == 2:
        return min(base * 2, top)
    if level >= 3:
        return top
    return base


def _minutes_since(moment: datetime, now: datetime) -> float:
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return (now - moment).total_seconds() / 60


def _taken(db, request_id: int) -> int:
    return (
        db.query(func.count(RequestResponse.id))
        .filter(
            RequestResponse.request_id == request_id,
            RequestResponse.status.in_(["Accepted", "Donated"]),
        )
        .scalar()
        or 0
    )


def escalate_one(db, request_id: int, now: datetime) -> bool:
    """Take the next escalation step for one request if it is due. Returns True if it did."""
    req = db.get(BloodRequest, request_id)
    if req is None or req.status != "Open" or req.created_at is None:
        return False
    level = req.escalation_level or 0
    if level >= MAX_LEVEL:
        return False

    delays = DELAYS_MINUTES.get(req.urgency or "Normal", DELAYS_MINUTES["Normal"])
    waited = _minutes_since(req.created_at, now)
    if waited < delays[level] * settings.escalation_time_scale:
        return False
    if _taken(db, req.id) >= req.units_needed:
        return False  # every slot is taken, nothing to escalate

    # The hospital needs a saved location before we can search around it. Check now,
    # because looking it up may commit and that would release the row lock below.
    hospital = db.get(Hospital, req.hospital_id)
    try:
        if hospital is None or not ensure_hospital_location(db, hospital):
            log.info("Escalation skipped for request %s: hospital has no location", req.id)
            return False
    except GeocodingUnavailable:
        log.info("Escalation postponed for request %s: address lookup unavailable", req.id)
        return False

    # Lock the row; if another process holds it, that process is escalating it right now.
    locked = (
        db.query(BloodRequest)
        .filter(
            BloodRequest.id == req.id,
            BloodRequest.status == "Open",
            BloodRequest.escalation_level == level,
        )
        .populate_existing()
        .with_for_update(skip_locked=True)
        .first()
    )
    if locked is None:
        db.rollback()
        return False

    new_level = level + 1
    base = RADIUS_KM
    alerts: list[dict] = []
    admin_text = None

    if new_level == 1:
        count, alerts = reminder_alerts(db, locked)
        what = f"reminded {count} donors who had not answered"
    else:
        radius = radius_for_level(new_level, base)
        locked.search_radius_km = radius
        count, alerts = notify_new_donors(db, locked, radius)
        what = f"widened the search to {radius:g} km and notified {count} new donors"

    locked.escalation_level = new_level
    locked.escalated_at = now

    if new_level == MAX_LEVEL:
        notified = (
            db.query(func.count(RequestResponse.id))
            .filter(RequestResponse.request_id == locked.id)
            .scalar()
            or 0
        )
        accepted = _taken(db, locked.id)
        message = (
            f"REQ-{locked.id} ({locked.blood_group}, {locked.units_needed} unit(s), {locked.urgency}) "
            f"from {hospital.hospital_name} is still unfilled after {int(waited)} minutes. "
            f"{accepted} of {locked.units_needed} slots taken; {notified} donors notified "
            f"within {request_radius(locked):g} km."
        )
        db.add(AdminAlert(request_id=locked.id, kind="request_unfilled", message=message))
        admin_text = message

    db.commit()
    log.info("Escalation: request %s reached level %s (%s)", request_id, new_level, what)

    if alerts:
        send_alerts(alerts)
    if admin_text:
        send_admin_alert(f"[Unfilled request] REQ-{request_id}", admin_text)
    return True


def run_once() -> int:
    """One pass over every open request. Returns how many were escalated."""
    done = 0
    db = SessionLocal()
    try:
        expire_old_requests(db)
        ids = [
            row[0]
            for row in db.query(BloodRequest.id)
            .filter(BloodRequest.status == "Open", BloodRequest.escalation_level < MAX_LEVEL)
            .all()
        ]
        now = datetime.now(timezone.utc)
        for request_id in ids:
            try:
                if escalate_one(db, request_id, now):
                    done += 1
            except Exception:
                db.rollback()
                log.exception("Escalation failed for request %s", request_id)
    finally:
        db.close()
    return done


async def escalation_loop() -> None:
    """Runs for the life of the server. Started from main.py."""
    await asyncio.sleep(5)
    log.info("Escalation loop started (every %ss, time scale %g)",
             settings.escalation_check_seconds, settings.escalation_time_scale)
    while True:
        try:
            await asyncio.to_thread(run_once)
        except Exception:
            log.exception("Escalation pass failed")
        await asyncio.sleep(settings.escalation_check_seconds)