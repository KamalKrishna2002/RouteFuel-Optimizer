from dataclasses import dataclass
import hashlib
import requests
from django.core.cache import cache


class RoutingError(Exception):
    pass


@dataclass
class RouteGeometry:
    distance_miles: float
    duration_minutes: float
    coordinates: list[list[float]]  # [[lon, lat], ...]
    external_call_made: bool
    provider: str = "OSRM"


def fetch_driving_route(
    start_lat: float,
    start_lon: float,
    finish_lat: float,
    finish_lon: float,
) -> RouteGeometry:
    """
    Fetches the driving route with exactly ONE call to the free OSRM Route API.
    Caches identical coordinate pairs in memory for speed.
    """
    coord_key = f"osrm:{start_lat:.5f},{start_lon:.5f};{finish_lat:.5f},{finish_lon:.5f}"
    cache_key = "route:" + hashlib.md5(coord_key.encode()).hexdigest()
    cached = cache.get(cache_key)
    if cached is not None:
        return RouteGeometry(
            distance_miles=cached["distance_miles"],
            duration_minutes=cached["duration_minutes"],
            coordinates=cached["coordinates"],
            external_call_made=False,
            provider="OSRM (cached)",
        )

    url = (
        f"https://router.project-osrm.org/route/v1/driving/"
        f"{start_lon:.6f},{start_lat:.6f};{finish_lon:.6f},{finish_lat:.6f}"
    )
    try:
        resp = requests.get(
            url,
            params={"overview": "full", "geometries": "geojson"},
            headers={"User-Agent": "RouteFuelOptimizer/1.0"},
            timeout=12,
        )
        resp.raise_for_status()
        payload = resp.json()
    except requests.RequestException as exc:
        raise RoutingError(f"Routing service request failed: {exc}") from exc

    if payload.get("code") != "Ok" or not payload.get("routes"):
        raise RoutingError(
            "No drivable US road route found between the selected start and finish locations."
        )

    route = payload["routes"][0]
    distance_miles = float(route["distance"]) / 1609.344
    duration_minutes = float(route["duration"]) / 60.0
    coordinates = route["geometry"]["coordinates"]

    cache.set(
        cache_key,
        {
            "distance_miles": distance_miles,
            "duration_minutes": duration_minutes,
            "coordinates": coordinates,
        },
        timeout=3600,
    )

    return RouteGeometry(
        distance_miles=distance_miles,
        duration_minutes=duration_minutes,
        coordinates=coordinates,
        external_call_made=True,
        provider="OSRM",
    )
