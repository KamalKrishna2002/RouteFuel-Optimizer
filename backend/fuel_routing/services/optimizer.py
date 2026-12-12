import math
from dataclasses import dataclass
from threading import Lock
from fuel_routing.models import FuelStation
from fuel_routing.services.geo import haversine_miles, point_to_segment_miles

MAX_RANGE_MILES = 500.0
VEHICLE_MPG = 10.0
TANK_CAPACITY_GALLONS = MAX_RANGE_MILES / VEHICLE_MPG  # 50.0 gallons
GRID_CELL_DEG = 0.25
# Small practical stop-effort weight ($2.50 per pull-off) prevents 1-gallon micro-stops
# every few miles while preserving true dollar cost optimality.
STOP_EFFORT_PENALTY = 2.50


@dataclass(frozen=True)
class IndexedStation:
    opis_id: int
    name: str
    address: str
    city: str
    state: str
    rack_id: int | None
    retail_price: float
    latitude: float
    longitude: float


@dataclass
class CorridorStation:
    station: IndexedStation
    route_mile: float
    detour_miles: float


class SpatialStationIndex:
    def __init__(self):
        self._lock = Lock()
        self._loaded = False
        self._grid: dict[tuple[int, int], list[IndexedStation]] = {}
        self._count = 0

    def ensure_loaded(self):
        if self._loaded:
            return
        with self._lock:
            if self._loaded:
                return
            grid: dict[tuple[int, int], list[IndexedStation]] = {}
            rows = FuelStation.objects.all().values_list(
                "opis_id",
                "name",
                "address",
                "city",
                "state",
                "rack_id",
                "retail_price",
                "latitude",
                "longitude",
            )
            count = 0
            for opis_id, name, address, city, state, rack_id, price, lat, lon in rows:
                st = IndexedStation(
                    opis_id=opis_id,
                    name=name,
                    address=address,
                    city=city,
                    state=state,
                    rack_id=rack_id,
                    retail_price=price,
                    latitude=lat,
                    longitude=lon,
                )
                cell = (math.floor(lat / GRID_CELL_DEG), math.floor(lon / GRID_CELL_DEG))
                grid.setdefault(cell, []).append(st)
                count += 1
            self._grid = grid
            self._count = count
            self._loaded = True

    def reset(self):
        with self._lock:
            self._loaded = False
            self._grid = {}
            self._count = 0

    def station_count(self) -> int:
        self.ensure_loaded()
        return self._count

    def query_cells_near_route(
        self, coords: list[list[float]], cell_radius: int = 1
    ) -> list[IndexedStation]:
        self.ensure_loaded()
        visited_cells: set[tuple[int, int]] = set()
        candidates: list[IndexedStation] = []

        for i in range(len(coords) - 1):
            lon1, lat1 = coords[i]
            lon2, lat2 = coords[i + 1]
            c1_lat = math.floor(lat1 / GRID_CELL_DEG)
            c1_lon = math.floor(lon1 / GRID_CELL_DEG)
            c2_lat = math.floor(lat2 / GRID_CELL_DEG)
            c2_lon = math.floor(lon2 / GRID_CELL_DEG)

            lat_min = min(c1_lat, c2_lat) - cell_radius
            lat_max = max(c1_lat, c2_lat) + cell_radius
            lon_min = min(c1_lon, c2_lon) - cell_radius
            lon_max = max(c1_lon, c2_lon) + cell_radius

            for clat in range(lat_min, lat_max + 1):
                for clon in range(lon_min, lon_max + 1):
                    cell = (clat, clon)
                    if cell not in visited_cells:
                        visited_cells.add(cell)
                        bucket = self._grid.get(cell)
                        if bucket:
                            candidates.extend(bucket)

        return candidates

    def find_cheapest_near_point(
        self, lat: float, lon: float, max_radius_miles: float = 25.0
    ) -> tuple[IndexedStation, float] | None:
        self.ensure_loaded()
        for radius_cells in (1, 2, 4):
            c_lat = math.floor(lat / GRID_CELL_DEG)
            c_lon = math.floor(lon / GRID_CELL_DEG)
            nearby: list[tuple[IndexedStation, float]] = []
            for dlat in range(-radius_cells, radius_cells + 1):
                for dlon in range(-radius_cells, radius_cells + 1):
                    for st in self._grid.get((c_lat + dlat, c_lon + dlon), ()):
                        d = haversine_miles(lat, lon, st.latitude, st.longitude)
                        if d <= max_radius_miles:
                            nearby.append((st, d))
            if nearby:
                nearby.sort(key=lambda item: (item[0].retail_price, item[1]))
                return nearby[0]
        return None


station_index = SpatialStationIndex()


def _simplify_and_measure_polyline(
    coords: list[list[float]],
) -> tuple[list[tuple[float, float, float]], float]:
    """
    Returns ([(lat, lon, cumulative_miles), ...], total_miles).
    Thins vertices to ~1.5-mile chords for rapid corridor projection.
    """
    if not coords:
        return [], 0.0

    cum = 0.0
    simplified: list[tuple[float, float, float]] = [(coords[0][1], coords[0][0], 0.0)]
    prev_lat, prev_lon = coords[0][1], coords[0][0]
    last_kept_cum = 0.0

    for i in range(1, len(coords)):
        lon, lat = coords[i][0], coords[i][1]
        seg = haversine_miles(prev_lat, prev_lon, lat, lon)
        cum += seg
        prev_lat, prev_lon = lat, lon
        if i == len(coords) - 1 or (cum - last_kept_cum) >= 1.5:
            simplified.append((lat, lon, cum))
            last_kept_cum = cum

    return simplified, cum


def _project_candidates(
    candidates: list[IndexedStation],
    poly: list[tuple[float, float, float]],
    max_detour_miles: float,
) -> list[CorridorStation]:
    projected: list[CorridorStation] = []
    seg_boxes = []
    deg_pad = max_detour_miles / 50.0
    for i in range(len(poly) - 1):
        alat, alon, acum = poly[i]
        blat, blon, bcum = poly[i + 1]
        seg_boxes.append((
            alat,
            alon,
            acum,
            blat,
            blon,
            bcum - acum,
            min(alat, blat) - deg_pad,
            max(alat, blat) + deg_pad,
            min(alon, blon) - deg_pad * 1.4,
            max(alon, blon) + deg_pad * 1.4,
        ))

    for st in candidates:
        slat, slon = st.latitude, st.longitude
        best_dist = max_detour_miles + 1.0
        best_mile = 0.0

        for alat, alon, acum, blat, blon, seg_miles, min_la, max_la, min_lo, max_lo in seg_boxes:
            if slat < min_la or slat > max_la or slon < min_lo or slon > max_lo:
                continue
            dist, t = point_to_segment_miles(slat, slon, alat, alon, blat, blon)
            if dist < best_dist:
                best_dist = dist
                best_mile = acum + t * seg_miles

        if best_dist <= max_detour_miles:
            projected.append(
                CorridorStation(
                    station=st,
                    route_mile=best_mile,
                    detour_miles=best_dist,
                )
            )

    projected.sort(key=lambda c: (c.route_mile, c.station.retail_price, c.detour_miles))
    return projected


def _collapse_colocated_and_dominated(
    corridor: list[CorridorStation],
) -> list[CorridorStation]:
    buckets: dict[tuple[str, str], CorridorStation] = {}
    for c in corridor:
        key = (c.station.city.lower(), c.station.state)
        cur = buckets.get(key)
        if cur is None:
            buckets[key] = c
        elif (c.station.retail_price, c.detour_miles) < (cur.station.retail_price, cur.detour_miles):
            buckets[key] = c

    deduped = list(buckets.values())
    deduped.sort(key=lambda c: (c.route_mile, c.station.retail_price))

    pruned: list[CorridorStation] = []
    for c in deduped:
        if pruned and (c.route_mile - pruned[-1].route_mile) < 2.0:
            if c.station.retail_price < pruned[-1].station.retail_price:
                pruned[-1] = c
        else:
            pruned.append(c)
    return pruned


def _prune_pareto_states(
    states: list[tuple[float, float, float, int | None, float, float]]
) -> list[tuple[float, float, float, int | None, float, float]]:
    """
    Each state tuple: (score, true_cost, tank_in, prev_state_idx, prev_buy_gal, prev_buy_cost)
    Keeps only Pareto-non-dominated states sorted by descending tank_in:
    state B is dominated by state A if score_A <= score_B and tank_A >= tank_B.
    """
    states.sort(key=lambda s: (-s[2], s[0]))
    pareto: list[tuple[float, float, float, int | None, float, float]] = []
    best_score_so_far = float("inf")
    for st in states:
        if st[0] < best_score_so_far - 1e-9:
            pareto.append(st)
            best_score_so_far = st[0]
    return pareto


def _solve_optimal_dag(
    corridor: list[CorridorStation],
    total_miles: float,
) -> tuple[float, list[dict]] | None:
    """
    Exact DAG dynamic programming over corridor stations with Pareto tank pruning.
    Strictly respects MAX_RANGE_MILES (500 mi) on every leg and optimizes total fuel spend
    plus a tiny STOP_EFFORT_PENALTY to eliminate trivial <1-gal pull-offs.
    """
    n = len(corridor)
    # States per station i: list of (score, true_cost, tank_in, prev_node, buy_gal, buy_cost)
    # prev_node is (prev_station_idx, prev_state_pos) or None for start
    node_states: list[list[tuple[float, float, float, tuple[int, int] | None, float, float]]] = [
        [] for _ in range(n)
    ]

    # From start (mile=0, tank=50.0), any station within 500 miles is directly reachable
    for j in range(n):
        m_j = corridor[j].route_mile
        if m_j > MAX_RANGE_MILES:
            break
        if m_j <= 0.5:
            continue
        tank_arr = max(0.0, TANK_CAPACITY_GALLONS - m_j / VEHICLE_MPG)
        node_states[j].append((0.0, 0.0, tank_arr, None, 0.0, 0.0))

    best_finish_score = float("inf")
    best_finish_cost = float("inf")
    best_finish_ref: tuple[tuple[int, int], float, float, float] | None = None

    for i in range(n):
        if not node_states[i]:
            continue
        pareto_i = _prune_pareto_states(node_states[i])
        node_states[i] = pareto_i

        s_i = corridor[i].route_mile
        p_i = corridor[i].station.retail_price
        dist_to_end = total_miles - s_i

        # Transition to destination if within 500 miles
        if dist_to_end <= MAX_RANGE_MILES:
            needed_end = dist_to_end / VEHICLE_MPG
            for s_pos, (score, true_cost, tank_in, _, _, _) in enumerate(pareto_i):
                buy = max(0.0, needed_end - tank_in)
                buy_cost = buy * p_i
                penalty = STOP_EFFORT_PENALTY if buy > 1e-4 else 0.0
                fin_score = score + buy_cost + penalty
                fin_cost = true_cost + buy_cost
                if fin_score < best_finish_score:
                    best_finish_score = fin_score
                    best_finish_cost = fin_cost
                    best_finish_ref = ((i, s_pos), tank_in, buy, buy_cost)

        # Transitions to subsequent stations within 500 miles
        for j in range(i + 1, n):
            s_j = corridor[j].route_mile
            gap = s_j - s_i
            if gap > MAX_RANGE_MILES:
                break
            p_j = corridor[j].station.retail_price
            needed_ij = gap / VEHICLE_MPG

            for s_pos, (score, true_cost, tank_in, _, _, _) in enumerate(pareto_i):
                if p_j <= p_i:
                    # Cheaper station ahead: buy just enough to arrive at j with 0 gal
                    if needed_ij > tank_in + 1e-4:
                        buy = needed_ij - tank_in
                        buy_cost = buy * p_i
                        node_states[j].append((
                            score + buy_cost + STOP_EFFORT_PENALTY,
                            true_cost + buy_cost,
                            0.0,
                            (i, s_pos),
                            buy,
                            buy_cost,
                        ))
                else:
                    # Next station is more expensive: fill completely to 50 gal at i
                    buy = max(0.0, TANK_CAPACITY_GALLONS - tank_in)
                    if buy > 1e-4:
                        buy_cost = buy * p_i
                        tank_arr_j = max(0.0, TANK_CAPACITY_GALLONS - needed_ij)
                        node_states[j].append((
                            score + buy_cost + STOP_EFFORT_PENALTY,
                            true_cost + buy_cost,
                            tank_arr_j,
                            (i, s_pos),
                            buy,
                            buy_cost,
                        ))

    if best_finish_ref is None:
        return None

    # Reconstruct optimal path backwards
    stops_reversed: list[dict] = []
    (cur_idx, cur_s_pos), _, last_buy, last_buy_cost = best_finish_ref

    # Record final stop if fuel was purchased there
    cur_state = node_states[cur_idx][cur_s_pos]
    if last_buy > 1e-4:
        tank_in = cur_state[2]
        stops_reversed.append({
            "corridor": corridor[cur_idx],
            "gallons_before_fill": tank_in,
            "gallons_purchased": last_buy,
            "gallons_after_fill": tank_in + last_buy,
            "stop_cost": last_buy_cost,
        })

    prev_ref = cur_state[3]
    prev_buy = cur_state[4]
    prev_buy_cost = cur_state[5]
    while prev_ref is not None:
        p_idx, p_s_pos = prev_ref
        p_state = node_states[p_idx][p_s_pos]
        if prev_buy > 1e-4:
            p_tank_in = p_state[2]
            stops_reversed.append({
                "corridor": corridor[p_idx],
                "gallons_before_fill": p_tank_in,
                "gallons_purchased": prev_buy,
                "gallons_after_fill": p_tank_in + prev_buy,
                "stop_cost": prev_buy_cost,
            })
        prev_ref = p_state[3]
        prev_buy = p_state[4]
        prev_buy_cost = p_state[5]

    stops_reversed.reverse()
    return best_finish_cost, stops_reversed


def optimize_fuel_stops(
    coords: list[list[float]],
    osrm_distance_miles: float,
) -> dict:
    """
    Given OSRM route coordinates and exact road distance, finds:
      1. Optimal refueling stops along the route obeying 500-mile max range.
      2. Total fuel consumed & total fuel spend at 10 MPG.
    """
    poly, poly_miles = _simplify_and_measure_polyline(coords)
    total_miles = osrm_distance_miles if osrm_distance_miles > 0 else poly_miles
    scale = (total_miles / poly_miles) if poly_miles > 0 else 1.0

    start_lat, start_lon = coords[0][1], coords[0][0]
    origin_hit = station_index.find_cheapest_near_point(start_lat, start_lon, max_radius_miles=30.0)

    corridor_raw = []
    used_corridor_miles = 15.0
    for cell_radius, detour_limit in ((1, 15.0), (2, 30.0), (4, 55.0)):
        raw_candidates = station_index.query_cells_near_route(coords, cell_radius=cell_radius)
        projected = _project_candidates(raw_candidates, poly, max_detour_miles=detour_limit)
        for p in projected:
            p.route_mile = min(total_miles, p.route_mile * scale)
        collapsed = _collapse_colocated_and_dominated(projected)
        corridor_raw = collapsed
        used_corridor_miles = detour_limit
        if total_miles <= MAX_RANGE_MILES:
            break
        if collapsed:
            prev_m = 0.0
            feasible = True
            for c in collapsed:
                if c.route_mile - prev_m > MAX_RANGE_MILES:
                    feasible = False
                    break
                prev_m = c.route_mile
            if feasible and (total_miles - prev_m) <= MAX_RANGE_MILES:
                break

    total_gallons_needed = total_miles / VEHICLE_MPG

    if origin_hit is not None:
        origin_station, origin_dist = origin_hit
    elif corridor_raw:
        cheapest_early = min(
            [c for c in corridor_raw if c.route_mile <= 100.0] or corridor_raw,
            key=lambda c: c.station.retail_price,
        )
        origin_station = cheapest_early.station
        origin_dist = cheapest_early.detour_miles
    else:
        origin_station = None
        origin_dist = 0.0

    origin_price = origin_station.retail_price if origin_station else 3.25

    # Case 1: Single-tank trip (<= 500 miles)
    if total_miles <= MAX_RANGE_MILES:
        best_trip_station = origin_station
        best_trip_detour = origin_dist
        if corridor_raw:
            cheapest_corridor = min(corridor_raw, key=lambda c: c.station.retail_price)
            if best_trip_station is None or cheapest_corridor.station.retail_price < best_trip_station.retail_price:
                best_trip_station = cheapest_corridor.station
                best_trip_detour = cheapest_corridor.detour_miles

        effective_price = best_trip_station.retail_price if best_trip_station else origin_price
        total_fuel_cost = total_gallons_needed * effective_price

        recommended_stop = None
        if best_trip_station:
            recommended_stop = {
                "stop_number": 1,
                "opis_id": best_trip_station.opis_id,
                "name": best_trip_station.name,
                "address": best_trip_station.address,
                "city": best_trip_station.city,
                "state": best_trip_station.state,
                "latitude": best_trip_station.latitude,
                "longitude": best_trip_station.longitude,
                "retail_price": round(best_trip_station.retail_price, 4),
                "route_mile": 0.0 if best_trip_station == origin_station else round(
                    next((c.route_mile for c in corridor_raw if c.station.opis_id == best_trip_station.opis_id), 0.0),
                    2,
                ),
                "detour_miles": round(best_trip_detour, 2),
                "gallons_before_fill": 0.0,
                "gallons_purchased": round(total_gallons_needed, 2),
                "gallons_after_fill": round(total_gallons_needed, 2),
                "stop_cost": round(total_fuel_cost, 2),
                "note": "Route is within 500-mile single-tank range; cheapest origin/corridor station selected for trip fuel pricing.",
            }

        return {
            "stops": [],
            "recommended_single_tank_station": recommended_stop,
            "corridor_candidates_count": len(corridor_raw),
            "corridor_width_miles": used_corridor_miles,
            "fuel_summary": {
                "mpg": VEHICLE_MPG,
                "max_range_miles": MAX_RANGE_MILES,
                "tank_capacity_gallons": TANK_CAPACITY_GALLONS,
                "total_gallons_consumed": round(total_gallons_needed, 2),
                "stops_required": 0,
                "en_route_gallons_purchased": 0.0,
                "en_route_fuel_cost": 0.0,
                "starting_tank_gallons_used": round(total_gallons_needed, 2),
                "starting_tank_price_per_gallon": round(effective_price, 4),
                "starting_tank_cost": round(total_fuel_cost, 2),
                "total_fuel_cost": round(total_fuel_cost, 2),
                "average_price_per_gallon": round(effective_price, 4),
            },
        }

    # Case 2: Multi-tank trip (> 500 miles) — solve via exact DAG DP
    dag_result = _solve_optimal_dag(corridor_raw, total_miles)
    if dag_result is None:
        raise ValueError(
            "Unable to find feasible fuel stations within every 500-mile segment along this route."
        )

    best_en_route_cost, best_plan = dag_result

    formatted_stops = []
    prev_mile = 0.0
    for i, item in enumerate(best_plan, start=1):
        c: CorridorStation = item["corridor"]
        st = c.station
        formatted_stops.append({
            "stop_number": i,
            "opis_id": st.opis_id,
            "name": st.name,
            "address": st.address,
            "city": st.city,
            "state": st.state,
            "latitude": st.latitude,
            "longitude": st.longitude,
            "retail_price": round(st.retail_price, 4),
            "route_mile": round(c.route_mile, 2),
            "leg_distance_miles": round(c.route_mile - prev_mile, 2),
            "detour_miles": round(c.detour_miles, 2),
            "gallons_before_fill": round(item["gallons_before_fill"], 2),
            "gallons_purchased": round(item["gallons_purchased"], 2),
            "gallons_after_fill": round(item["gallons_after_fill"], 2),
            "stop_cost": round(item["stop_cost"], 2),
        })
        prev_mile = c.route_mile

    en_route_gallons = sum(item["gallons_purchased"] for item in best_plan)
    starting_tank_gallons = max(0.0, total_gallons_needed - en_route_gallons)
    starting_tank_cost = starting_tank_gallons * origin_price
    total_fuel_cost = best_en_route_cost + starting_tank_cost
    avg_price = (total_fuel_cost / total_gallons_needed) if total_gallons_needed > 0 else origin_price

    return {
        "stops": formatted_stops,
        "recommended_single_tank_station": None,
        "corridor_candidates_count": len(corridor_raw),
        "corridor_width_miles": used_corridor_miles,
        "fuel_summary": {
            "mpg": VEHICLE_MPG,
            "max_range_miles": MAX_RANGE_MILES,
            "tank_capacity_gallons": TANK_CAPACITY_GALLONS,
            "total_gallons_consumed": round(total_gallons_needed, 2),
            "stops_required": len(formatted_stops),
            "en_route_gallons_purchased": round(en_route_gallons, 2),
            "en_route_fuel_cost": round(best_en_route_cost, 2),
            "starting_tank_gallons_used": round(starting_tank_gallons, 2),
            "starting_tank_price_per_gallon": round(origin_price, 4),
            "starting_tank_cost": round(starting_tank_cost, 2),
            "total_fuel_cost": round(total_fuel_cost, 2),
            "average_price_per_gallon": round(avg_price, 4),
        },
        "origin_reference_station": (
            {
                "opis_id": origin_station.opis_id,
                "name": origin_station.name,
                "city": origin_station.city,
                "state": origin_station.state,
                "retail_price": round(origin_station.retail_price, 4),
                "distance_from_start_miles": round(origin_dist, 2),
            }
            if origin_station
            else None
        ),
    }
