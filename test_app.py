import os
import tempfile
import unittest
from app import app

FLAT = {"district": "Кировский", "address": "ул. Тестовая, 1", "material": "кирпич",
        "rooms": 2, "area": 50.5, "floor": 3, "price": 5000000, "year": 2000}


class Tests(unittest.TestCase):
    def setUp(self):
        app.config["DB"] = os.path.join(tempfile.mkdtemp(), "t.db")
        self.c = app.test_client()

    def test_crud(self):
        new = self.c.post("/flats", json=FLAT)
        self.assertEqual(new.status_code, 201)
        url = f"/flats/{new.json['id']}"
        self.assertEqual(self.c.put(url, json={**FLAT, "price": 1}).json["price"], 1)
        self.assertEqual(self.c.delete(url).status_code, 204)
        self.assertEqual(self.c.get(url).status_code, 404)

    def test_sort_and_stats(self):
        prices = [f["price"] for f in self.c.get("/flats?sort=price&order=desc").json]
        self.assertEqual(prices, sorted(prices, reverse=True))
        self.assertEqual(self.c.get("/flats/stats").json["price"]["max"], max(prices))

    def test_bad_input(self):
        self.assertEqual(self.c.post("/flats", json={**FLAT, "rooms": -1}).status_code, 400)
        self.assertEqual(self.c.get("/flats?sort=bad").status_code, 400)


if __name__ == "__main__":
    unittest.main()
