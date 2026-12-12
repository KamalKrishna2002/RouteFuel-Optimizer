import math

EARTH_RADIUS_MILES = 3958.7613
MILES_PER_DEG_LAT = 69.0

US_STATES = {
    "AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas",
    "CA": "California", "CO": "Colorado", "CT": "Connecticut", "DE": "Delaware",
    "FL": "Florida", "GA": "Georgia", "HI": "Hawaii", "ID": "Idaho",
    "IL": "Illinois", "IN": "Indiana", "IA": "Iowa", "KS": "Kansas",
    "KY": "Kentucky", "LA": "Louisiana", "ME": "Maine", "MD": "Maryland",
    "MA": "Massachusetts", "MI": "Michigan", "MN": "Minnesota", "MS": "Mississippi",
    "MO": "Missouri", "MT": "Montana", "NE": "Nebraska", "NV": "Nevada",
    "NH": "New Hampshire", "NJ": "New Jersey", "NM": "New Mexico", "NY": "New York",
    "NC": "North Carolina", "ND": "North Dakota", "OH": "Ohio", "OK": "Oklahoma",
    "OR": "Oregon", "PA": "Pennsylvania", "RI": "Rhode Island", "SC": "South Carolina",
    "SD": "South Dakota", "TN": "Tennessee", "TX": "Texas", "UT": "Utah",
    "VT": "Vermont", "VA": "Virginia", "WA": "Washington", "WV": "West Virginia",
    "WI": "Wisconsin", "WY": "Wyoming", "DC": "District of Columbia",
}

US_STATE_NAME_TO_CODE = {v.lower(): k for k, v in US_STATES.items()}
US_STATE_NAME_TO_CODE["washington dc"] = "DC"
US_STATE_NAME_TO_CODE["washington d c"] = "DC"
US_STATE_NAME_TO_CODE["d c"] = "DC"

NON_US_PROVINCE_CODES = {"AB", "BC", "MB", "NB", "NL", "NS", "NT", "NU", "ON", "PE", "QC", "SK", "YT"}


def haversine_miles(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    rlat1 = math.radians(lat1)
    rlon1 = math.radians(lon1)
    rlat2 = math.radians(lat2)
    rlon2 = math.radians(lon2)
    dlat = rlat2 - rlat1
    dlon = rlon2 - rlon1
    a = math.sin(dlat / 2.0) ** 2 + math.cos(rlat1) * math.cos(rlat2) * math.sin(dlon / 2.0) ** 2
    return 2.0 * EARTH_RADIUS_MILES * math.asin(min(1.0, math.sqrt(a)))


def is_in_us_bounds(lat: float, lon: float) -> bool:
    # Contiguous US (including slightly overlapping border buffers handled by country check)
    if 24.3 <= lat <= 49.5 and -125.0 <= lon <= -66.8:
        return True
    # Alaska
    if 51.0 <= lat <= 71.6 and -179.5 <= lon <= -129.9:
        return True
    # Hawaii
    if 18.8 <= lat <= 22.4 and -160.5 <= lon <= -154.7:
        return True
    return False


def point_to_segment_miles(
    plat: float,
    plon: float,
    alat: float,
    alon: float,
    blat: float,
    blon: float,
) -> tuple[float, float]:
    """
    Fast local projection of point P onto segment A->B.
    Returns (distance_miles, projection_fraction_t in [0, 1]).
    """
    cos_lat = math.cos(math.radians((alat + blat) * 0.5))
    ax, ay = alon * cos_lat * MILES_PER_DEG_LAT, alat * MILES_PER_DEG_LAT
    bx, by = blon * cos_lat * MILES_PER_DEG_LAT, blat * MILES_PER_DEG_LAT
    px, py = plon * cos_lat * MILES_PER_DEG_LAT, plat * MILES_PER_DEG_LAT

    dx = bx - ax
    dy = by - ay
    seg_len_sq = dx * dx + dy * dy
    if seg_len_sq <= 1e-12:
        return math.hypot(px - ax, py - ay), 0.0

    t = ((px - ax) * dx + (py - ay) * dy) / seg_len_sq
    if t < 0.0:
        t = 0.0
    elif t > 1.0:
        t = 1.0

    proj_x = ax + t * dx
    proj_y = ay + t * dy
    return math.hypot(px - proj_x, py - proj_y), t
