import csv
import gzip
import json
from pathlib import Path
from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import transaction
from fuel_routing.models import FuelStation, USCity

US_STATES = {
    "AL", "AK", "AZ", "AR", "CA", "CO", "CT", "DE", "FL", "GA",
    "HI", "ID", "IL", "IN", "IA", "KS", "KY", "LA", "ME", "MD",
    "MA", "MI", "MN", "MS", "MO", "MT", "NE", "NV", "NH", "NJ",
    "NM", "NY", "NC", "ND", "OH", "OK", "OR", "PA", "RI", "SC",
    "SD", "TN", "TX", "UT", "VT", "VA", "WA", "WV", "WI", "WY", "DC",
}


class Command(BaseCommand):
    help = "Import and deduplicate US fuel stations from CSV and load US city centroids."

    def add_arguments(self, parser):
        parser.add_argument(
            "--csv",
            type=str,
            default=str(settings.FUEL_CSV_PATH),
            help="Path to the fuel prices CSV file.",
        )

    def handle(self, *args, **options):
        csv_path = Path(options["csv"])
        coords_path = Path(settings.DATA_DIR) / "station_city_coords.json"
        cities_gz_path = Path(settings.DATA_DIR) / "us_cities.json.gz"

        with open(coords_path, "r", encoding="utf-8") as f:
            city_coords = json.load(f)

        deduped = {}
        skipped_non_us = 0
        skipped_invalid = 0

        with open(csv_path, "r", newline="", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            for row in reader:
                state = (row.get("State") or "").strip().upper()
                if state not in US_STATES:
                    skipped_non_us += 1
                    continue

                city = (row.get("City") or "").strip()
                try:
                    opis_id = int((row.get("OPIS Truckstop ID") or "").strip())
                    price = float((row.get("Retail Price") or "").strip())
                except (ValueError, TypeError):
                    skipped_invalid += 1
                    continue

                if price <= 0 or price > 25:
                    skipped_invalid += 1
                    continue

                coord = city_coords.get(f"{city}|{state}")
                if not coord:
                    skipped_invalid += 1
                    continue

                rack_raw = (row.get("Rack ID") or "").strip()
                rack_id = int(rack_raw) if rack_raw.isdigit() else None
                name = " ".join((row.get("Truckstop Name") or "").strip().split())
                address = " ".join((row.get("Address") or "").strip().split())

                existing = deduped.get(opis_id)
                if existing is None:
                    deduped[opis_id] = {
                        "opis_id": opis_id,
                        "name": name,
                        "address": address,
                        "city": city,
                        "state": state,
                        "rack_id": rack_id,
                        "retail_price": price,
                        "latitude": float(coord[0]),
                        "longitude": float(coord[1]),
                        "raw_rows_count": 1,
                    }
                else:
                    existing["raw_rows_count"] += 1
                    # Keep lowest valid retail price; prefer longer/descriptive station name
                    if price < existing["retail_price"]:
                        existing["retail_price"] = price
                    if len(name) > len(existing["name"]):
                        existing["name"] = name

        stations = [FuelStation(**item) for item in deduped.values()]

        with transaction.atomic():
            FuelStation.objects.all().delete()
            FuelStation.objects.bulk_create(stations, batch_size=1000)

        self.stdout.write(
            self.style.SUCCESS(
                f"Imported {len(stations)} US fuel stations "
                f"(skipped {skipped_non_us} non-US rows, {skipped_invalid} invalid rows)."
            )
        )

        if cities_gz_path.exists():
            with gzip.open(cities_gz_path, "rt", encoding="utf-8") as f:
                city_map = json.load(f)
            city_objs = []
            for key, val in city_map.items():
                norm_name, st = key.split("|", 1)
                city_objs.append(
                    USCity(
                        norm_name=norm_name,
                        state=st,
                        display_name=val[2],
                        latitude=float(val[0]),
                        longitude=float(val[1]),
                    )
                )
            with transaction.atomic():
                USCity.objects.all().delete()
                USCity.objects.bulk_create(city_objs, batch_size=5000)

            self.stdout.write(
                self.style.SUCCESS(f"Imported {len(city_objs)} US city centroids.")
            )
