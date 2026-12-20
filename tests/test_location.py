import json
import unittest
from zoneinfo import ZoneInfo

from bazi_app.app import app


class BirthplaceTests(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()
        self.birth = dict(year=1990, month=7, day=12, hour=10, minute=30,
                          longitude=-74.006, gender="female")

    def chart(self, **location):
        response = self.client.post("/api/bazi", json=self.birth | location)
        self.assertEqual(response.status_code, 200, response.get_json())
        return response.get_json()

    def test_city_uses_offset_at_birth_not_today(self):
        self.assertEqual(self.chart(timezone="America/New_York"), self.chart(utc_offset=-4))
        self.birth["month"] = 1
        self.assertEqual(self.chart(timezone="America/New_York"), self.chart(utc_offset=-5))

    def test_compatibility_accepts_city_and_manual_offset(self):
        response = self.client.post("/api/compatibility", json={
            "a": self.birth | {"timezone": "America/New_York"},
            "b": self.birth | {"longitude": 85.3206, "utc_offset": 5.75},
        })
        self.assertEqual(response.status_code, 200, response.get_json())
        self.assertEqual(response.get_json()["a"], self.chart(utc_offset=-4))
        self.assertEqual(response.get_json()["b"], self.chart(longitude=85.3206, utc_offset=5.75))

    def test_map_and_timezone_catalog(self):
        with self.client.get("/static/world-map.json") as response:
            self.assertEqual(response.status_code, 200)
            data = json.loads(response.data)
            response.close()
        self.assertTrue(data["paths"])
        self.assertIn("Kuala Lumpur", {city[0] for city in data["cities"]})
        for name, code, lat, lon, timezone in data["cities"]:
            self.assertTrue(-90 <= lat <= 90 and -180 <= lon <= 180, name)
            ZoneInfo(timezone)
