"""Helpers for nearby buddy discovery: coarse locations, distances, blocks.

No PostGIS (PythonAnywhere + MySQL): we prefilter with a lat/lng bounding
box in SQL and compute haversine distances in Python.
"""
import math

from django.db.models import Q

from .models import Block

EARTH_RADIUS_KM = 6371.0
HOME_PRECISION = 1          # decimal places kept for home areas: 0.1 deg ~ 11 km
MAX_HOME_SPOTS = 5
DEFAULT_RADIUS_KM = 100
MAX_RADIUS_KM = 250
# (upper bound km, label). Distances are only ever shown as one of these.
DISTANCE_BANDS = [
    (10, 'same area'),
    (25, 'under 25 km'),
    (50, 'under 50 km'),
    (100, 'under 100 km'),
    (250, 'under 250 km'),
]
DISCIPLINES = ('static', 'dynamic', 'depth')


def coarsen(lat, lng):
    """Round a home location so the stored value can't pinpoint a person."""
    return round(float(lat), HOME_PRECISION), round(float(lng), HOME_PRECISION)


def parse_lat_lng(lat, lng):
    try:
        lat, lng = float(lat), float(lng)
    except (TypeError, ValueError):
        return None
    if not (math.isfinite(lat) and math.isfinite(lng)):
        return None
    if not (-90 <= lat <= 90 and -180 <= lng <= 180):
        return None
    return lat, lng


def haversine_km(lat1, lng1, lat2, lng2):
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_RADIUS_KM * math.asin(min(1.0, math.sqrt(a)))


def distance_band(km):
    if km is None:
        return None
    for limit, label in DISTANCE_BANDS:
        if km < limit:
            return label
    return 'far away'


def bounding_box_q(lat, lng, radius_km, lat_field, lng_field):
    """A Q that keeps rows inside a box around (lat, lng). Over-inclusive by
    design; callers filter on the exact haversine distance afterwards."""
    dlat = radius_km / 111.0
    cos_lat = max(math.cos(math.radians(lat)), 0.01)
    dlng = radius_km / (111.0 * cos_lat)
    q = Q(**{f'{lat_field}__gte': lat - dlat, f'{lat_field}__lte': lat + dlat})
    lo, hi = lng - dlng, lng + dlng
    if dlng >= 180:
        return q
    if lo < -180:   # box wraps the antimeridian
        return q & (Q(**{f'{lng_field}__gte': lo + 360}) | Q(**{f'{lng_field}__lte': hi}))
    if hi > 180:
        return q & (Q(**{f'{lng_field}__gte': lo}) | Q(**{f'{lng_field}__lte': hi - 360}))
    return q & Q(**{f'{lng_field}__gte': lo, f'{lng_field}__lte': hi})


def blocked_ids(user_id):
    """Users hidden from user_id: those they blocked and those who blocked them."""
    ids = set()
    for blocker, blocked in Block.objects.filter(
        Q(blocker_id=user_id) | Q(blocked_id=user_id)
    ).values_list('blocker_id', 'blocked_id'):
        ids.add(blocked if blocker == user_id else blocker)
    return ids


def is_blocked_between(a, b):
    return Block.objects.filter(
        Q(blocker_id=a, blocked_id=b) | Q(blocker_id=b, blocked_id=a)
    ).exists()
