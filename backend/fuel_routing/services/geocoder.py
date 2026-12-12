import hashlib
import re
from dataclasses import dataclass
import requests
from django.core.cache import cache
from fuel_routing.models import GeocodeCache, USCity
from fuel_routing.services.geo import (
    NON_US_PROVINCE_CODES,
    US_STATES,
    US_STATE_NAME_TO_CODE,
    is_in_us_bounds,
)


class LocationValidationError(Exception):
    pass


@dataclass
class GeocodedLocation:
    query: str
    display_name: str
    latitude: float
    longitude: float
    state: str
    source: str
    external_call_made: bool = False


def _norm_city(s: str) -> str:
    s = s.strip().lower()
    s = re.sub(r"[^a-z0-9 ]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _parse_state_token(token: str) -> str | None:
    t = re.sub(r"[^a-zA-Z ]+", " ", token).strip()
    if not t:
        return None
    upper = t.upper()
    if upper in US_STATES:
        return upper
    if upper in NON_US_PROVINCE_CODES:
        return f"NON_US:{upper}"
    return US_STATE_NAME_TO_CODE.get(t.lower())


def _try_parse_city_state(query: str) -> tuple[str, str] | None:
    cleaned = re.sub(r",?\s*(USA|United States|U\.S\.A\.|U\.S\.)$", "", query.strip(), flags=re.I).strip()
    if "," in cleaned:
        parts = [p.strip() for p in cleaned.split(",") if p.strip()]
        if len(parts) == 2:
            st = _parse_state_token(parts[1])
            if st:
                return parts[0], st
    else:
        tokens = cleaned.split()
        if len(tokens) >= 2:
            st = _parse_state_token(tokens[-1])
            if st:
                return " ".join(tokens[:-1]), st
            if len(tokens) >= 3:
                st2 = _parse_state_token(" ".join(tokens[-2:]))
                if st2:
                    return " ".join(tokens[:-2]), st2
    return None


def geocode_us_location(raw_query: str) -> GeocodedLocation:
    query = " ".join((raw_query or "").strip().split())
    if not query:
        raise LocationValidationError("Location cannot be empty.")

    # Reject obvious non-US qualifiers early
    if re.search(r"\b(canada|mexico|uk|united kingdom|england|france|germany|australia|ontario|quebec|alberta|british columbia)\b", query, re.I):
        raise LocationValidationError(f"Location '{query}' appears to be outside the United States. Both start and finish must be within the USA.")

    # 1. Direct "lat, lon" support
    coord_match = re.fullmatch(r"(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)", query)
    if coord_match:
        lat = float(coord_match.group(1))
        lon = float(coord_match.group(2))
        if not is_in_us_bounds(lat, lon):
            raise LocationValidationError(f"Coordinates ({lat}, {lon}) are outside the United States.")
        return GeocodedLocation(
            query=query,
            display_name=f"{lat:.4f}, {lon:.4f}",
            latitude=lat,
            longitude=lon,
            state="",
            source="coordinates",
            external_call_made=False,
        )

    cache_key = "geo:" + hashlib.md5(query.lower().encode()).hexdigest()
    mem_hit = cache.get(cache_key)
    if mem_hit is not None:
        return GeocodedLocation(**{**mem_hit, "external_call_made": False})

    # 2. Local USCity index for fast 0-API-call resolution of "City, ST"
    parsed_cs = _try_parse_city_state(query)
    if parsed_cs:
        city_part, state_part = parsed_cs
        if state_part.startswith("NON_US:"):
            raise LocationValidationError(
                f"Location '{query}' is outside the United States. Both start and finish must be within the USA."
            )
        norm_c = _norm_city(city_part)
        # Handle common city aliases that differ in GeoNames populated places
        if norm_c in {"nyc", "new york", "new york city"} and state_part == "NY":
            norm_c = "new york city"
        city_obj = USCity.objects.filter(norm_name=norm_c, state=state_part).first()
        if city_obj:
            res = GeocodedLocation(
                query=query,
                display_name=city_obj.display_name,
                latitude=city_obj.latitude,
                longitude=city_obj.longitude,
                state=city_obj.state,
                source="local_us_index",
                external_call_made=False,
            )
            cache.set(cache_key, {
                "query": res.query,
                "display_name": res.display_name,
                "latitude": res.latitude,
                "longitude": res.longitude,
                "state": res.state,
                "source": res.source,
            })
            return res

    # 3. Persistent SQLite GeocodeCache
    db_hit = GeocodeCache.objects.filter(query_key=query.lower()).first()
    if db_hit:
        res = GeocodedLocation(
            query=query,
            display_name=db_hit.display_name,
            latitude=db_hit.latitude,
            longitude=db_hit.longitude,
            state=db_hit.state,
            source=f"cache:{db_hit.source}",
            external_call_made=False,
        )
        cache.set(cache_key, {
            "query": res.query,
            "display_name": res.display_name,
            "latitude": res.latitude,
            "longitude": res.longitude,
            "state": res.state,
            "source": res.source,
        })
        return res

    # 4. External free geocoder (Photon, with US Census fallback for street addresses)
    photon_result = _query_photon_us(query)
    if photon_result is not None:
        GeocodeCache.objects.update_or_create(
            query_key=query.lower(),
            defaults={
                "display_name": photon_result.display_name,
                "latitude": photon_result.latitude,
                "longitude": photon_result.longitude,
                "state": photon_result.state,
                "source": photon_result.source,
            },
        )
        cache.set(cache_key, {
            "query": photon_result.query,
            "display_name": photon_result.display_name,
            "latitude": photon_result.latitude,
            "longitude": photon_result.longitude,
            "state": photon_result.state,
            "source": photon_result.source,
        })
        return photon_result

    raise LocationValidationError(
        f"Could not find a valid United States location for '{query}'. Try including city and state (e.g., 'Austin, TX')."
    )


def _query_photon_us(query: str) -> GeocodedLocation | None:
    try:
        resp = requests.get(
            "https://photon.komoot.io/api/",
            params={"q": query, "limit": 6},
            headers={"User-Agent": "RouteFuelOptimizer/1.0"},
            timeout=6,
        )
        resp.raise_for_status()
        features = resp.json().get("features", [])
    except Exception:
        features = []

    if not features:
        return _query_census_us(query)

    # Check if top matches are explicitly non-US (e.g. "Toronto", "London")
    us_features = [f for f in features if (f.get("properties") or {}).get("countrycode") == "US"]
    if not us_features:
        top_country = (features[0].get("properties") or {}).get("country", "")
        if top_country:
            raise LocationValidationError(
                f"Location '{query}' resolved to {top_country}, outside the USA. Both start and finish must be within the USA."
            )
        return _query_census_us(query)

    feat = us_features[0]
    props = feat.get("properties", {})
    lon, lat = feat["geometry"]["coordinates"]
    if not is_in_us_bounds(lat, lon):
        return None

    name_parts = []
    if props.get("housenumber") and props.get("street"):
        name_parts.append(f"{props['housenumber']} {props['street']}")
    elif props.get("name"):
        name_parts.append(props["name"])
    city = props.get("city") or props.get("town") or props.get("village")
    if city and city not in name_parts:
        name_parts.append(city)
    state_raw = props.get("state", "")
    state_code = _parse_state_token(state_raw) or state_raw[:4]
    if state_code and not state_code.startswith("NON_US:"):
        name_parts.append(state_code)

    display_name = ", ".join(name_parts) if name_parts else query
    return GeocodedLocation(
        query=query,
        display_name=display_name,
        latitude=float(lat),
        longitude=float(lon),
        state=state_code if state_code and not state_code.startswith("NON_US:") else "",
        source="photon",
        external_call_made=True,
    )


def _query_census_us(query: str) -> GeocodedLocation | None:
    try:
        resp = requests.get(
            "https://geocoding.geo.census.gov/geocoder/locations/onelineaddress",
            params={
                "address": query,
                "benchmark": "Public_AR_Current",
                "format": "json",
            },
            timeout=6,
        )
        resp.raise_for_status()
        matches = resp.json().get("result", {}).get("addressMatches", [])
        if not matches:
            return None
        top = matches[0]
        coords = top["coordinates"]
        lat = float(coords["y"])
        lon = float(coords["x"])
        if not is_in_us_bounds(lat, lon):
            return None
        return GeocodedLocation(
            query=query,
            display_name=top.get("matchedAddress", query),
            latitude=lat,
            longitude=lon,
            state="",
            source="us_census",
            external_call_made=True,
        )
    except Exception:
        return None
