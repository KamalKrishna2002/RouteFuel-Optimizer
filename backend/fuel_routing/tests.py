from unittest.mock import patch
from django.test import TestCase
from rest_framework.test import APIClient
from fuel_routing.models import FuelStation, USCity
from fuel_routing.services.optimizer import station_index
from fuel_routing.services.routing import RouteGeometry


class FuelRouteOptimizationTests(TestCase):
    def setUp(self):
        station_index.reset()
        USCity.objects.create(
            norm_name="origin city",
            state="TX",
            display_name="Origin City, TX",
            latitude=30.0,
            longitude=-98.0,
        )
        USCity.objects.create(
            norm_name="dest city",
            state="OK",
            display_name="Dest City, OK",
            latitude=40.0,
            longitude=-98.0,
        )
        # Straight north-south corridor ~690 miles (10 degrees latitude)
        # Stations at ~200mi ($3.50), ~350mi ($2.60 - cheap!), ~600mi ($3.80)
        FuelStation.objects.create(
            opis_id=1001,
            name="Origin Cheap",
            address="I-35 Exit 1",
            city="Origin City",
            state="TX",
            retail_price=3.00,
            latitude=30.05,
            longitude=-98.0,
        )
        FuelStation.objects.create(
            opis_id=1002,
            name="Expensive Early",
            address="I-35 Exit 200",
            city="Midway South",
            state="OK",
            retail_price=3.50,
            latitude=32.9,
            longitude=-98.0,
        )
        FuelStation.objects.create(
            opis_id=1003,
            name="Cheap Hub",
            address="I-35 Exit 350",
            city="Midway Hub",
            state="OK",
            retail_price=2.60,
            latitude=35.07,
            longitude=-98.0,
        )
        FuelStation.objects.create(
            opis_id=1004,
            name="Expensive Late",
            address="I-35 Exit 600",
            city="Midway North",
            state="KS",
            retail_price=3.80,
            latitude=38.7,
            longitude=-98.0,
        )
        self.client = APIClient()

    def test_rejects_non_us_location(self):
        res = self.client.post(
            "/api/route/",
            {"start": "Toronto, ON", "finish": "Origin City, TX"},
            format="json",
        )
        self.assertEqual(res.status_code, 400)
        self.assertIn("outside the United States", res.json()["error"])

    def test_optimal_multi_stop_route_single_routing_call(self):
        # 10 deg lat ~ 690.5 miles, 11 points along lon -98.0
        coords = [[-98.0, 30.0 + i] for i in range(11)]
        mock_route = RouteGeometry(
            distance_miles=690.0,
            duration_minutes=620.0,
            coordinates=coords,
            external_call_made=True,
        )
        with patch("fuel_routing.views.fetch_driving_route", return_value=mock_route) as mock_osrm:
            res = self.client.post(
                "/api/route/",
                {"start": "Origin City, TX", "finish": "Dest City, OK"},
                format="json",
            )
            self.assertEqual(mock_osrm.call_count, 1)

        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertEqual(data["diagnostics"]["external_api_calls"]["routing_api"], 1)
        self.assertEqual(data["diagnostics"]["external_api_calls"]["geocoding_api"], 0)
        # Optimal stop must pick Cheap Hub ($2.60) around mile 350 and carry enough to finish 690mi!
        stops = data["fuel_stops"]
        self.assertEqual(len(stops), 1)
        self.assertEqual(stops[0]["opis_id"], 1003)
        self.assertAlmostEqual(data["fuel_summary"]["total_gallons_consumed"], 69.0, places=2)
        # 50 gal starting tank at $3.00 ($150) + 19 gal bought at Cheap Hub at $2.60 ($49.40) = $199.40
        self.assertAlmostEqual(data["fuel_summary"]["total_fuel_cost"], 199.40, places=2)
