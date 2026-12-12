export interface GeocodedPoint {
  query: string;
  display_name: string;
  state: string;
  latitude: number;
  longitude: number;
  geocode_source: string;
}

export interface FuelStop {
  stop_number: number;
  opis_id: number;
  name: string;
  address: string;
  city: string;
  state: string;
  latitude: number;
  longitude: number;
  retail_price: number;
  route_mile: number;
  leg_distance_miles?: number;
  detour_miles: number;
  gallons_before_fill: number;
  gallons_purchased: number;
  gallons_after_fill: number;
  stop_cost: number;
  note?: string;
}

export interface FuelSummary {
  mpg: number;
  max_range_miles: number;
  tank_capacity_gallons: number;
  total_gallons_consumed: number;
  stops_required: number;
  en_route_gallons_purchased: number;
  en_route_fuel_cost: number;
  starting_tank_gallons_used: number;
  starting_tank_price_per_gallon: number;
  starting_tank_cost: number;
  total_fuel_cost: number;
  average_price_per_gallon: number;
}

export interface RouteResponse {
  start: GeocodedPoint;
  finish: GeocodedPoint;
  route: {
    provider: string;
    distance_miles: number;
    duration_minutes: number;
    osm_directions_url: string;
    geometry: {
      type: 'LineString';
      coordinates: [number, number][];
    };
  };
  fuel_summary: FuelSummary;
  fuel_stops: FuelStop[];
  recommended_single_tank_station: FuelStop | null;
  origin_reference_station?: {
    opis_id: number;
    name: string;
    city: string;
    state: string;
    retail_price: number;
    distance_from_start_miles: number;
  } | null;
  diagnostics: {
    elapsed_ms: number;
    external_api_calls: {
      routing_api: number;
      geocoding_api: number;
      total: number;
    };
    corridor_width_miles: number;
    corridor_candidates_evaluated: number;
    station_database_count: number;
  };
}
