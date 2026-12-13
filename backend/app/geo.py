"""Distance and address lookup.

Everything that turns text into coordinates goes through lookup(), so moving to a paid
geocoder later means replacing _search() only. The free OpenStreetMap Nominatim service
allows about one request a second, so calls are spaced out, repeated lookups are cached
and a failing request is retried a couple of times before we give up.

Two different outcomes are kept apart on purpose:
  * lookup() returns None                -> the address does not exist (the user should fix it)
  * lookup() raises GeocodingUnavailable -> the service is down (the user should retry)
"""
import json
import logging
import math
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import NamedTuple, Optional

from sqlalchemy.orm import Session

from .config import settings
from .models import Hospital

log = logging.getLogger(__name__)

# One radius for the whole app (set MATCH_RADIUS_KM in backend/.env, default 5).
RADIUS_KM = settings.match_radius_km

UNAVAILABLE_MESSAGE = "Address lookup is temporarily unavailable. Please try again in a few minutes."

MIN_INTERVAL = 1.1        # seconds between requests to the geocoder
MAX_TRIES = 3             # tries per lookup before raising GeocodingUnavailable
TIMEOUT = 8               # seconds per request
CACHE_MAX = 2000          # addresses kept in memory
MISS_TTL = 600            # seconds an "address not found" answer is remembered

_PIN = re.compile(r"\b\d{3}\s?\d{3}\b")  # Indian PIN code


class GeocodingUnavailable(Exception):
    """The geocoding service could not be reached or kept failing."""


class Place(NamedTuple):
    latitude: float
    longitude: float
    label: str  # how the geocoder describes the match, so a person can confirm it


# ------------------------------------------------------------------ distance

def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def bounding_box(lat: float, lon: float, radius_km: float = RADIUS_KM):
    """(min_lat, max_lat, min_lon, max_lon) of a square that fully contains the circle.
    Used in SQL so exact distance is only measured for donors who are close."""
    radius_km = radius_km * 1.01  # small safety margin
    dlat = radius_km / 111.0
    dlon = radius_km / (111.0 * max(math.cos(math.radians(lat)), 0.01))
    return lat - dlat, lat + dlat, lon - dlon, lon + dlon


# ------------------------------------------------------------------ geocoding

_rate_lock = threading.Lock()
_cache_lock = threading.Lock()
_last_call = 0.0
_found: dict[str, Place] = {}
_missed: dict[str, float] = {}


def _search(query: str) -> Optional[Place]:
    """One lookup against Nominatim. This is the only function to replace for another provider."""
    global _last_call
    params = urllib.parse.urlencode({"q": query, "format": "json", "limit": 1, "countrycodes": "in"})
    agent = "BloodDonorFinder/1.0" + (f" ({settings.support_email})" if settings.support_email else "")
    request = urllib.request.Request(
        "https://nominatim.openstreetmap.org/search?" + params, headers={"User-Agent": agent}
    )

    for attempt in range(1, MAX_TRIES + 1):
        with _rate_lock:  # keep requests at least MIN_INTERVAL apart, across all threads
            wait = MIN_INTERVAL - (time.monotonic() - _last_call)
            if wait > 0:
                time.sleep(wait)
            _last_call = time.monotonic()
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
                data = json.load(response)
            if not data:
                return None
            item = data[0]
            return Place(float(item["lat"]), float(item["lon"]), item.get("display_name") or query)
        except urllib.error.HTTPError as err:
            log.warning("Geocoder HTTP %s for %r (try %s/%s)", err.code, query, attempt, MAX_TRIES)
            if not (err.code == 429 or err.code >= 500):
                break  # any other 4xx will not fix itself
        except (urllib.error.URLError, TimeoutError, OSError, ValueError, KeyError, IndexError) as err:
            log.warning("Geocoder error for %r (try %s/%s): %s", query, attempt, MAX_TRIES, err)
        if attempt < MAX_TRIES:
            time.sleep(1.5 * attempt)
    raise GeocodingUnavailable(query)


def lookup(query: str) -> Optional[Place]:
    """Address text -> Place, or None if there is no such place. Raises GeocodingUnavailable
    if the service is down. Found places are cached; failures are never cached."""
    key = " ".join(query.lower().split())
    with _cache_lock:
        hit = _found.get(key)
        if hit is not None:
            return hit
        missed_at = _missed.get(key)
        if missed_at is not None and time.monotonic() - missed_at < MISS_TTL:
            return None

    place = _search(query)

    with _cache_lock:
        store = _found if place is not None else _missed
        if len(store) >= CACHE_MAX:
            store.pop(next(iter(store)))
        if place is not None:
            _found[key] = place
        else:
            _missed[key] = time.monotonic()
    return place


def geocode(query: str) -> Optional[tuple[float, float]]:
    """Older callers: (latitude, longitude) or None. May raise GeocodingUnavailable."""
    place = lookup(query)
    return (place.latitude, place.longitude) if place else None


def locate_area(area: str, city: str) -> Optional[Place]:
    """A donor's area or locality."""
    return lookup(f"{area.strip()}, {city.strip()}, India")


def address_attempts(address: str, city: str) -> list[str]:
    """Search texts to try for a hospital address, most precise first (at most 5).
    Indian street addresses often fail when searched whole, so we also try the address without
    its PIN code, then drop leading parts (door number, building name) one at a time. At least
    two parts always remain, so we never end up searching for just the city."""
    parts = [p.strip() for p in address.split(",") if p.strip()]
    if not parts:
        return []
    variants = [parts]
    no_pin = [p for p in (_PIN.sub("", p).strip(" -") for p in parts) if p]
    if no_pin and no_pin != parts:
        variants.append(no_pin)
    base = variants[-1]
    for start in range(1, min(len(base) - 1, 4)):
        variants.append(base[start:])

    attempts = []
    for v in variants:
        text = ", ".join(v)
        if city.strip().lower() not in text.lower():
            text += f", {city.strip()}"
        text += ", India"
        if text not in attempts:
            attempts.append(text)
    return attempts


def locate_address(address: str, city: str) -> Optional[Place]:
    """A hospital's address. Returns None if no attempt finds it. We never fall back to the
    middle of the city: a wrong location is worse than no location."""
    for text in address_attempts(address, city):
        place = lookup(text)
        if place is not None:
            return place
    return None


def ensure_hospital_location(db: Session, hospital: Hospital) -> bool:
    """Make sure the hospital has saved coordinates, looking them up from its address if not.
    Returns False if the address cannot be found. Raises GeocodingUnavailable if the service is down."""
    if hospital.latitude is not None and hospital.longitude is not None:
        return True
    if not hospital.address:
        return False
    place = locate_address(hospital.address, hospital.city)
    if place is None:
        return False
    hospital.latitude, hospital.longitude = place.latitude, place.longitude
    db.commit()
    return True