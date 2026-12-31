"""五專展示端點：只掛載 demo5 router，不需要 PocketBase。"""

import base64
import json
import unittest
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

from routers import demo5api

app = FastAPI()
app.include_router(demo5api.router)
client = TestClient(app)
COOKIE = {"Cookie": "sessionid=fake-session-id-for-demo5"}
PARAMS = {"school_name": "Cool College"}


def get(path, **params):
    return client.get(f"/api/demo5/{path}", params={**PARAMS, **params}, headers=COOKIE)


class Demo5Tests(unittest.TestCase):
    def test_school_config_marks_junior_college(self):
        schools = json.loads(Path("school.json").read_text(encoding="utf-8"))
        school = schools["Cool College"]
        self.assertEqual((school["vision"], school["type"], school["url"]["login"]),
                         ("demo5", "junior_college", "/api/demo5/login"))

    def test_lists_and_curriculum(self):
        merits, demerits = get("merit_demerit").json()["data"]
        self.assertTrue(merits and demerits)
        periods = {r["period"] for r in get("attendance").json()["data"]}
        self.assertIn("早", periods)
        schedule = [s for subject in get("curriculum").json()["data"].values() for s in subject["schedule"]]
        self.assertTrue({"早", "午"} <= {s["period"] for s in schedule})
        self.assertIn("六", {s["weekday"] for s in schedule})

    def test_exam_menu_urls_resolve(self):
        menu = get("exam_menu").json()["data"]
        for item in menu:
            result = get("exam_results", exam=item["url"])
            self.assertEqual(result.status_code, 200)
            self.assertEqual(result.json()["data"]["exam_info"], item["name"])
            encoded = base64.b64encode(item["url"].encode()).decode()
            self.assertEqual(get("exam_results", exam=encoded).json(), result.json())
        self.assertEqual(get("exam_results", exam="100:1:1").status_code, 404)
        self.assertEqual(get("exam_results", exam=base64.b64encode(b"100:1:1").decode()).status_code, 404)

    def test_grades_one_to_five(self):
        for grade in (1, 2, 3):
            response = get("semester_scores", semester=grade)
            self.assertEqual(response.status_code, 200)
            self.assertTrue(response.json()["data"]["subject_scores"])
        for grade in (4, 5):
            self.assertEqual(get("semester_scores", semester=grade).status_code, 404)
        self.assertEqual(get("semester_scores", semester=6).status_code, 422)

    def test_requires_cookie_and_login(self):
        self.assertEqual(client.get("/api/demo5/curriculum", params=PARAMS).status_code, 422)
        response = client.post("/api/demo5/login")
        self.assertEqual(response.json(), "done")
        self.assertIn("sessionid", response.cookies)


if __name__ == "__main__":
    unittest.main()
