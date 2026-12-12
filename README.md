# RouteFuel Optimizer

A high-speed US route-planning and optimal fuel-stop API built with **Django 5.2** and **Django REST Framework**, paired with an interactive **React + Leaflet** web interface. Given any start and finish location in the United States, the service computes a driving route with **a single call** to a free routing API (OSRM), identifies the most cost-effective fuel stops along the corridor obeying a **500-mile maximum vehicle range**, and calculates total fuel spend at **10 MPG**.

---

## Features

- **Single-Call External Routing**: Uses the free [OSRM Routing API](https://router.project-osrm.org/) (`overview=full`, GeoJSON) once per route request and caches repeated lookups in memory.
- **Zero-Call Local US Station & City Indexing**:
  - Imports and deduplicates **6,626 US fuel stations** from `public/assets/aistudio/fuel-prices-for-be-assessment_c704371f.csv` (filtering out non-US rows and selecting the lowest valid retail price per `OPIS Truckstop ID`).
  - Pre-indexed **178,239 US populated places** (`backend/data/us_cities.json.gz`) allow instant `City, ST` geocoding without external API calls, with automatic fallback to [Photon](https://photon.komoot.io/) and the [US Census Geocoder](https://geocoding.geo.census.gov/) for street addresses and ZIP codes.
  - Strict US-only validation rejects non-US locations with a `400 Bad Request`.
- **Exact Optimal Refueling Solver (500 mi / 10 MPG)**:
  - Uses an in-memory `0.25° × 0.25°` spatial grid to extract corridor stations within 15 miles of the route (widening automatically only in sparse regions).
  - Solves a Pareto-pruned DAG dynamic program over the corridor assuming a **50-gallon tank (500-mile max range)** and **10 MPG** fuel economy, guaranteeing every leg is `<= 500` miles while minimizing total fuel cost.
- **Interactive Map & API Inspector UI**:
  - Displays the route polyline, origin/destination markers, and numbered fuel stops on OpenStreetMap via Leaflet.
  - Includes a built-in API Inspector with copyable `cURL` commands, external API call counters, and formatted JSON responses.

---

## Tech Stack

- **Backend**: Python 3.11+, Django 5.2, Django REST Framework, Gunicorn, SQLite
- **Routing & Geocoding (Free APIs)**: OSRM (`router.project-osrm.org`), Photon (`photon.komoot.io`), US Census Geocoder, OpenStreetMap tiles
- **Frontend & Dev Proxy**: React 19, TypeScript, Vite, Tailwind CSS v4, Leaflet, Express (`server.ts`)

---

## Prerequisites

Ensure the following are installed on your system:

- **Python** `3.11+` (`python3` / `python`) and `pip`
- **Node.js** `20+` (`22+` recommended) and `npm`
- Internet access for live OSRM routing, OpenStreetMap tiles, and fallback street-address geocoding

---

## Quick Start (After Cloning from GitHub)

### 1. Clone the repository

```bash
git clone <your-repo-url>
cd <repo-directory>
```

### 2. Set up the Python / Django backend

Create and activate a virtual environment, install dependencies, run database migrations, and load the US fuel station & city index:

**macOS / Linux:**

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements.txt

python backend/manage.py migrate
python backend/manage.py import_fuel_stations
```

**Windows (PowerShell):**

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r backend/requirements.txt

python backend/manage.py migrate
python backend/manage.py import_fuel_stations
```

> `import_fuel_stations` parses `public/assets/aistudio/fuel-prices-for-be-assessment_c704371f.csv`, joins coordinates from `backend/data/station_city_coords.json`, and loads **6,626 US fuel stations** plus **178,239 US city centroids** into `backend/db.sqlite3`.

### 3. Install Node.js frontend dependencies

```bash
npm install
```

### 4. Run the application

#### Option A: Full-Stack App (Recommended — macOS / Linux)

Starts Express + Vite on port `3000` and spawns the Django Gunicorn WSGI server internally on port `8001` (proxying `/api/*` to Django):

```bash
npm run dev
```

Open **http://localhost:3000** in your browser.

#### Option B: Run Django & Frontend Separately (Windows / macOS / Linux)

Because Gunicorn does not support Windows natively, Windows users (or developers wanting separate terminals) can run Django's server directly on port `8001` alongside the Express/Vite server on port `3000`:

**Terminal 1 — Django API (port `8001`):**

```bash
python backend/manage.py runserver 127.0.0.1:8001
```

**Terminal 2 — Frontend + Proxy (port `3000`):**

```bash
npm run dev
```

Open **http://localhost:3000** in your browser, or query the Django API directly at **http://127.0.0.1:8001/api/route/**.

---

## Production Build

```bash
npm run build
NODE_ENV=production npm start
```

---

## API Reference

Base URL: `http://localhost:3000/api` (or `http://127.0.0.1:8001/api` when calling Django directly)

### `GET /api/health/`

Returns service status and the number of indexed US fuel stations.

```bash
curl http://localhost:3000/api/health/
```

```json
{
  "status": "ok",
  "framework": "Django 5.2",
  "indexed_us_stations": 6626
}
```

### `POST /api/route/` (also supports `GET /api/route/?start=...&finish=...` and `/api/fuel-route/`)

Calculates the driving route, optimal refueling stops within a 500-mile max range, and total fuel cost at 10 MPG.

**Request (`POST`):**

```bash
curl -X POST "http://localhost:3000/api/route/" \
  -H "Content-Type: application/json" \
  -d '{"start": "Chicago, IL", "finish": "Austin, TX"}'
```

**Request (`GET`):**

```bash
curl "http://localhost:3000/api/route/?start=New%20York,%20NY&finish=Los%20Angeles,%20CA"
```

**Sample Response (`200 OK`):**

```json
{
  "start": {
    "query": "Chicago, IL",
    "display_name": "Chicago, IL",
    "state": "IL",
    "latitude": 41.85003,
    "longitude": -87.65005,
    "geocode_source": "local_us_index"
  },
  "finish": {
    "query": "Austin, TX",
    "display_name": "Austin, TX",
    "state": "TX",
    "latitude": 30.26715,
    "longitude": -97.74306,
    "geocode_source": "local_us_index"
  },
  "route": {
    "provider": "OSRM",
    "distance_miles": 1161.11,
    "duration_minutes": 1034.2,
    "osm_directions_url": "https://www.openstreetmap.org/directions?...",
    "geometry": {
      "type": "LineString",
      "coordinates": [[-87.65005, 41.85003], "..."]
    }
  },
  "fuel_summary": {
    "mpg": 10.0,
    "max_range_miles": 500.0,
    "tank_capacity_gallons": 50.0,
    "total_gallons_consumed": 116.11,
    "stops_required": 2,
    "en_route_gallons_purchased": 66.11,
    "en_route_fuel_cost": 189.66,
    "starting_tank_gallons_used": 50.0,
    "starting_tank_price_per_gallon": 3.059,
    "starting_tank_cost": 152.95,
    "total_fuel_cost": 342.61,
    "average_price_per_gallon": 2.9507
  },
  "fuel_stops": [
    {
      "stop_number": 1,
      "opis_id": 1234,
      "name": "HUCKS FOOD & FUEL #379",
      "address": "I-57, EXIT 54",
      "city": "Marion",
      "state": "IL",
      "latitude": 37.73061,
      "longitude": -88.93313,
      "retail_price": 2.929,
      "route_mile": 313.55,
      "leg_distance_miles": 313.55,
      "detour_miles": 1.48,
      "gallons_before_fill": 18.64,
      "gallons_purchased": 30.5,
      "gallons_after_fill": 49.14,
      "stop_cost": 89.34
    }
  ],
  "diagnostics": {
    "elapsed_ms": 1018.04,
    "external_api_calls": {
      "routing_api": 1,
      "geocoding_api": 0,
      "total": 1
    },
    "corridor_width_miles": 15.0,
    "corridor_candidates_evaluated": 106,
    "station_database_count": 6626
  }
}
```

### `GET /api/stations/?state=TX`

Returns total station count and the 10 lowest-priced fuel stations (optionally filtered by US state code).

---

## Running Tests & Checks

```bash
# Django unit tests (US validation, single routing API call, optimal refueling math)
python backend/manage.py test fuel_routing

# Frontend TypeScript check
npm run lint

# Frontend production bundle check
npm run build
```

---

## Project Structure

```text
├── backend/
│   ├── config/                  # Django project settings, URLs, WSGI/ASGI
│   ├── data/                    # Pre-resolved US station & city centroid lookups
│   ├── fuel_routing/
│   │   ├── management/commands/ # `import_fuel_stations` CSV loader
│   │   ├── services/            # `geo.py`, `geocoder.py`, `routing.py`, `optimizer.py`
│   │   ├── models.py            # FuelStation, USCity, GeocodeCache
│   │   ├── views.py             # DRF API endpoints
│   │   └── tests.py             # Automated backend test suite
│   ├── manage.py
│   └── requirements.txt
├── public/assets/aistudio/      # Source fuel price CSV dataset
├── src/
│   ├── components/              # `RouteMap.tsx`, `StopLedger.tsx`, `ApiInspector.tsx`
│   ├── types/route.ts           # API TypeScript definitions
│   └── App.tsx                  # Main split-view application
├── server.ts                    # Express server + Vite middleware + Django reverse proxy
├── package.json
└── README.md
```
