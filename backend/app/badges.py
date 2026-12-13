"""Donor milestone badges.

Nothing is stored in the database. Badges are worked out from the donor's confirmed
donations, so the count always matches the Donation History page."""
from datetime import datetime, timezone
from typing import Optional

from pydantic import BaseModel

# (donations needed, key, title, description). To add or change a badge, edit this list.
MILESTONES = [
    (1, "first-donation", "First donation", "Your first confirmed donation. Thank you for showing up."),
    (3, "three-donations", "3 donations", "Three confirmed donations. You keep coming back to help."),
    (5, "five-donations", "5 donations", "Five confirmed donations. A real commitment."),
    (10, "ten-donations", "10 donations", "Ten confirmed donations. An inspiration to others."),
]

EARLIEST = datetime.min.replace(tzinfo=timezone.utc)


class BadgeOut(BaseModel):
    key: str
    title: str
    description: str
    threshold: int
    earned: bool
    earned_on: Optional[datetime] = None  # the date of the donation that reached this badge
    remaining: int  # donations still needed (0 once earned)


class BadgesOut(BaseModel):
    donation_count: int
    badges: list[BadgeOut]


def build_badges(donation_dates: list[Optional[datetime]]) -> BadgesOut:
    """donation_dates: the date of every confirmed donation, in any order."""
    count = len(donation_dates)
    ordered = sorted(donation_dates, key=lambda d: d or EARLIEST)
    badges = []
    for threshold, key, title, description in MILESTONES:
        earned = count >= threshold
        badges.append(BadgeOut(
            key=key,
            title=title,
            description=description,
            threshold=threshold,
            earned=earned,
            earned_on=ordered[threshold - 1] if earned else None,
            remaining=max(0, threshold - count),
        ))
    return BadgesOut(donation_count=count, badges=badges)
