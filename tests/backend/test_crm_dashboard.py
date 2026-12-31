"""CRM Dashboard: pure helpers, page files and wiring (no site needed)."""

import json
import sys
import types
import unittest
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PAGE = ROOT / "reckon_crm" / "reckon_crm" / "page" / "reckon_crm_dashboard"


def _stub_frappe():
    if "frappe" in sys.modules and getattr(sys.modules["frappe"], "_reckon_real", False):
        return
    frappe = sys.modules.get("frappe") or types.ModuleType("frappe")
    frappe.whitelist = getattr(frappe, "whitelist", lambda *a, **k: (lambda f: f))
    utils = sys.modules.get("frappe.utils") or types.ModuleType("frappe.utils")
    for name in ("add_months", "flt", "get_first_day", "getdate", "nowdate"):
        if not hasattr(utils, name):
            setattr(utils, name, lambda *a, **k: None)
    frappe.utils = utils
    sys.modules.setdefault("frappe", frappe)
    sys.modules.setdefault("frappe.utils", utils)


_stub_frappe()
from reckon_crm.api import dashboard


class HelperTests(unittest.TestCase):
    def test_previous_period_is_same_length_just_before(self):
        self.assertEqual(dashboard.previous_period(date(2026, 7, 1), date(2026, 12, 31)),
                         (date(2025, 12, 29), date(2026, 6, 30)))
        self.assertEqual(dashboard.previous_period(date(2026, 12, 24), date(2026, 12, 24)),
                         (date(2026, 12, 23), date(2026, 12, 23)))

    def test_change(self):
        self.assertEqual(dashboard.change(15, 10), 50.0)
        self.assertEqual(dashboard.change(5, 10), -50.0)
        self.assertIsNone(dashboard.change(3, 0))
        self.assertEqual(dashboard.change(0, 0), 0.0)

    def test_month_buckets_cut_to_range_and_twelve_months(self):
        buckets = dashboard.month_buckets(date(2026, 11, 15), date(2027, 1, 10))
        self.assertEqual([b[0] for b in buckets], ["Nov 26", "Dec 26", "Jan 27"])
        self.assertEqual(buckets[0][1], date(2026, 11, 15))
        self.assertEqual(buckets[1][2], date(2026, 12, 31))
        self.assertEqual(buckets[-1][2], date(2027, 1, 10))
        self.assertEqual(len(dashboard.month_buckets(date(2024, 1, 1), date(2026, 12, 31))), 12)

    def test_bucket_counts_take_dates_and_datetimes(self):
        buckets = dashboard.month_buckets(date(2026, 11, 1), date(2026, 12, 31))
        self.assertEqual(dashboard.bucket_counts(
            [date(2026, 11, 3), datetime(2026, 12, 5, 9, 0), None, date(2026, 10, 1)], buckets), [1, 1])

    def test_win_rate_and_tally(self):
        self.assertEqual(dashboard.win_rate(3, 1), 75.0)
        self.assertEqual(dashboard.win_rate(0, 0), 0.0)
        rows = [{"s": "Lost"}, {"s": "New"}, {"s": None}, {"s": "New"}]
        self.assertEqual(dashboard.tally(rows, "s", ["New", "Lost"]),
                         [{"label": "New", "count": 2}, {"label": "Lost", "count": 1}, {"label": "Not set", "count": 1}])


class TeamTests(unittest.TestCase):
    def rows(self):
        return [{"person": "a", "area": "Dhaka", "status": "Completed", "v": 10}, {"person": "a", "area": None, "status": "Planned", "v": 5},
                {"person": None, "area": "Dhaka", "status": "Missed", "v": 1}]

    def test_filters_match_people_territories_and_not_set(self):
        rows = self.rows()
        pick = lambda **kw: [r["v"] for r in rows if dashboard.matches(r, **kw)]  # noqa: E731
        self.assertEqual(pick(), [10, 5, 1])
        self.assertEqual(pick(salesperson="a"), [10, 5])
        self.assertEqual(pick(salesperson="a", territory="Dhaka"), [10])
        self.assertEqual(pick(territory=dashboard.NOT_SET), [5])
        self.assertEqual(pick(salesperson=dashboard.NOT_SET), [1])

    def test_performance_counts_and_order(self):
        rows = self.rows()
        groups = {"leads": rows, "won": rows[:2], "visits": rows}
        people = dashboard.performance(groups, "person", lambda r: r["v"])
        self.assertEqual([p["key"] for p in people], ["a", dashboard.NOT_SET])
        self.assertEqual({k: people[0][k] for k in ("leads", "won", "won_value", "visits", "visits_completed", "calls")},
                         {"leads": 2, "won": 2, "won_value": 15, "visits": 2, "visits_completed": 1, "calls": 0})
        areas = {a["key"]: a["leads"] for a in dashboard.performance(groups, "area", lambda r: r["v"])}
        self.assertEqual(areas, {"Dhaka": 2, dashboard.NOT_SET: 1})

    def test_choices_come_from_the_visible_rows_only(self):
        self.assertEqual(dashboard.options(self.rows(), "person", {"a": "Ayesha"}),
                         [{"value": "a", "label": "Ayesha"}, {"value": dashboard.NOT_SET, "label": "Not set"}])
        self.assertEqual(dashboard.options([{"area": "X"}], "area"), [{"value": "X", "label": "X"}])


class VisitMapTests(unittest.TestCase):
    def setUp(self):
        from reckon_crm.api import visit_map
        self.map = visit_map

    def row(self, name, user, **values):
        return {"name": name, "assigned_to": user, "status": "Completed", "reference_doctype": "CRM Lead", "reference_name": "L1",
                "checkin_time": "2026-12-31 09:05:00", "checkout_time": None, "checkin_latitude": 23.8, "checkin_longitude": 90.4,
                "checkout_latitude": 0, "checkout_longitude": 0, "geo_status": "Within Radius", "outcome": None, **values}

    def test_visits_are_grouped_by_person_in_order(self):
        rows = [self.row("V1", "b"), self.row("V2", "a"), self.row("V3", "b", checkin_latitude=0, checkin_longitude=0)]
        data = self.map.build(rows, {("CRM Lead", "L1"): "Rahim"}, {"a": "Ayesha", "b": "Babul"})
        self.assertEqual([p["name"] for p in data["people"]], ["Ayesha", "Babul"])
        self.assertEqual([(v["name"], v["order"]) for v in data["people"][1]["visits"]], [("V1", 1), ("V3", 2)])
        self.assertIsNone(data["people"][1]["visits"][1]["checkin"])  # no location, not a point in the sea
        self.assertEqual(data["people"][0]["visits"][0]["checkin_time"], "09:05")
        only = self.map.build(rows, {}, {}, "a")
        self.assertEqual((len(only["people"]), len(only["salespersons"])), (1, 2))

    def test_bad_coordinates_are_not_drawn(self):
        for lat, lon in ((None, 1), ("x", 1), (91, 0), (0, 181), (0, 0)):
            self.assertIsNone(self.map.point(lat, lon))

    def test_page_is_registered_and_open_to_crm_tenants(self):
        from reckon_crm.saas_constants import DESK_PAGES
        folder = PAGE.parent / "reckon_crm_visit_map"
        meta = json.loads((folder / "reckon_crm_visit_map.json").read_text())
        self.assertEqual(meta["name"], "reckon-crm-visit-map")
        self.assertIn(meta["name"], DESK_PAGES)
        self.assertIn(f'frappe.pages["{meta["name"]}"]', (folder / "reckon_crm_visit_map.js").read_text(encoding="utf-8"))
        sidebar = json.loads((ROOT / "reckon_crm/reckon_crm/sidebar/reckon_crm/reckon_crm.json").read_text())
        self.assertIn(meta["name"], {i.get("link_to") for i in sidebar["items"]})
        source = (ROOT / "reckon_crm/api/visit_map.py").read_text()
        self.assertNotIn("ignore_permissions", source)


class PageTests(unittest.TestCase):
    def test_page_files(self):
        meta = json.loads((PAGE / "reckon_crm_dashboard.json").read_text())
        self.assertEqual((meta["doctype"], meta["name"], meta["module"], meta["standard"]),
                         ("Page", "reckon-crm-dashboard", "Reckon CRM", "Yes"))
        self.assertIn("Sales User", {r["role"] for r in meta["roles"]})
        js = (PAGE / "reckon_crm_dashboard.js").read_text(encoding="utf-8")
        self.assertIn('frappe.pages["reckon-crm-dashboard"]', js)
        self.assertIn("reckon_crm.api.dashboard.dashboard_data", js)
        self.assertIn("escape_html", js)
        self.assertTrue((PAGE / "reckon_crm_dashboard.css").exists())

    def test_api_reads_through_permission_aware_lists_only(self):
        src = (ROOT / "reckon_crm" / "api" / "dashboard.py").read_text()
        self.assertIn("frappe.get_list(", src)
        self.assertNotIn("frappe.db.sql", src)
        self.assertNotIn("ignore_permissions", src)
        # Calls have no company: only those on a lead or deal the person can open are counted.
        self.assertIn("readable", src)

    def test_page_does_not_take_a_doctype_route(self):
        # Desk resolves a DocType slug before a Page: "crm-dashboard" is Frappe CRM's "CRM Dashboard" DocType.
        meta = json.loads((PAGE / "reckon_crm_dashboard.json").read_text())
        self.assertNotIn(meta["name"], {"crm-dashboard", "crm-lead", "crm-deal", "crm-field-visit"})

    def test_sidebar_and_workspace_are_newer_than_the_page(self):
        # Migrate re-imports a Sidebar or Workspace only when its file's `modified` is newer than the site's copy, so a
        # link change without a newer date never reaches a site (the Dashboard item kept the old crm-dashboard link).
        page = json.loads((PAGE / "reckon_crm_dashboard.json").read_text())
        for path in ("sidebar/reckon_crm/reckon_crm.json", "workspace/reckon_crm/reckon_crm.json"):
            doc = json.loads((ROOT / "reckon_crm/reckon_crm" / path).read_text())
            self.assertGreaterEqual(doc["modified"], "2026-12-24 17:30:00", path)
            self.assertNotIn("crm-dashboard", {i.get("link_to") for i in doc.get("items", doc.get("shortcuts", []))})
        self.assertEqual(page["name"], "reckon-crm-dashboard")

    def test_dashboard_is_the_landing_page(self):
        from reckon_crm.redirects import resolve
        from reckon_crm.saas_constants import HOME_ROUTE
        self.assertEqual(HOME_ROUTE, "/desk/reckon-crm/reckon-crm-dashboard")
        self.assertEqual(resolve("/crm"), "/desk/reckon-crm/reckon-crm-dashboard")
        sidebar = json.loads((ROOT / "reckon_crm/reckon_crm/sidebar/reckon_crm/reckon_crm.json").read_text())
        self.assertEqual((sidebar["items"][0]["link_type"], sidebar["items"][0]["link_to"]), ("Page", "reckon-crm-dashboard"))
        workspace = json.loads((ROOT / "reckon_crm/reckon_crm/workspace/reckon_crm/reckon_crm.json").read_text())
        self.assertIn("reckon-crm-dashboard", {s["link_to"] for s in workspace["shortcuts"]})


if __name__ == "__main__":
    unittest.main()
