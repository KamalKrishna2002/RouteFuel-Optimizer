import time
from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response
from fuel_routing.models import FuelStation
from fuel_routing.services.geocoder import LocationValidationError, geocode_us_location
from fuel_routing.services.optimizer import optimize_fuel_stops, station_index
from fuel_routing.services.routing import RoutingError, fetch_driving_route


@api_view(["GET"])
def health_check(request):
    count = station_index.station_count()
    return Response(
        {
            "status": "ok",
            "framework": "Django 5.2",
            "indexed_us_stations": count,
        }
    )


@api_view(["GET", "POST"])
def optimal_fuel_route(request):
    t0 = time.perf_counter()

    if request.method == "POST":
        start_raw = request.data.get("start", "")
        finish_raw = request.data.get("finish", "")
    else:
        start_raw = request.query_params.get("start", "")
        finish_raw = request.query_params.get("finish", "")

    if not str(start_raw).strip() or not str(finish_raw).strip():
        return Response(
            {
                "error": "Both 'start' and 'finish' USA locations are required.",
                "example": {"start": "Chicago, IL", "finish": "Austin, TX"},
            },
            status=status.HTTP_400_BAD_REQUEST,
        )

    try:
        start_loc = geocode_us_location(str(start_raw))
        finish_loc = geocode_us_location(str(finish_raw))
    except LocationValidationError as exc:
        return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

    try:
        route = fetch_driving_route(
            start_loc.latitude,
            start_loc.longitude,
            finish_loc.latitude,
            finish_loc.longitude,
        )
    except RoutingError as exc:
        return Response({"error": str(exc)}, status=status.HTTP_502_BAD_GATEWAY)

    try:
        opt = optimize_fuel_stops(route.coordinates, route.distance_miles)
    except ValueError as exc:
        return Response({"error": str(exc)}, status=status.HTTP_422_UNPROCESSABLE_ENTITY)

    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    geocoding_calls = int(start_loc.external_call_made) + int(finish_loc.external_call_made)
    routing_calls = int(route.external_call_made)

    # Compact OpenStreetMap directions link for headless API consumers
    osm_url = (
        f"https://www.openstreetmap.org/directions?engine=fossgis_osrm_car&route="
        f"{start_loc.latitude:.5f}%2C{start_loc.longitude:.5f}%3B"
        f"{finish_loc.latitude:.5f}%2C{finish_loc.longitude:.5f}"
    )

    coords = route.coordinates
    if len(coords) > 1500:
        step = len(coords) / 1499.0
        sampled = [coords[int(i * step)] for i in range(1499)]
        sampled.append(coords[-1])
        map_coords = sampled
    else:
        map_coords = coords

    return Response(
        {
            "start": {
                "query": start_loc.query,
                "display_name": start_loc.display_name,
                "state": start_loc.state,
                "latitude": round(start_loc.latitude, 6),
                "longitude": round(start_loc.longitude, 6),
                "geocode_source": start_loc.source,
            },
            "finish": {
                "query": finish_loc.query,
                "display_name": finish_loc.display_name,
                "state": finish_loc.state,
                "latitude": round(finish_loc.latitude, 6),
                "longitude": round(finish_loc.longitude, 6),
                "geocode_source": finish_loc.source,
            },
            "route": {
                "provider": route.provider,
                "distance_miles": round(route.distance_miles, 2),
                "duration_minutes": round(route.duration_minutes, 1),
                "osm_directions_url": osm_url,
                "geometry": {
                    "type": "LineString",
                    "coordinates": map_coords,
                },
            },
            "fuel_summary": opt["fuel_summary"],
            "fuel_stops": opt["stops"],
            "recommended_single_tank_station": opt["recommended_single_tank_station"],
            "origin_reference_station": opt.get("origin_reference_station"),
            "diagnostics": {
                "elapsed_ms": elapsed_ms,
                "external_api_calls": {
                    "routing_api": routing_calls,
                    "geocoding_api": geocoding_calls,
                    "total": routing_calls + geocoding_calls,
                },
                "corridor_width_miles": opt["corridor_width_miles"],
                "corridor_candidates_evaluated": opt["corridor_candidates_count"],
                "station_database_count": station_index.station_count(),
            },
        }
    )


@api_view(["GET"])
def station_stats(request):
    state = (request.query_params.get("state") or "").strip().upper()
    qs = FuelStation.objects.all()
    if state:
        qs = qs.filter(state=state)
    total = qs.count()
    cheapest = list(
        qs.order_by("retail_price")[:10].values(
            "opis_id", "name", "address", "city", "state", "retail_price", "latitude", "longitude"
        )
    )
    return Response(
        {
            "total_stations": total,
            "state_filter": state or "ALL_US",
            "cheapest_stations": cheapest,
        }
    )
