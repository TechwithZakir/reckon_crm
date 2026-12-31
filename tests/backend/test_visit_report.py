"""Visit report, follow-up, reminders and Missed: rules that need no site."""

import importlib
import json
import sys
import types
import unittest
from datetime import date, datetime, time, timedelta
from pathlib import Path
from unittest.mock import Mock, patch

from test_visit_service import Record, VisitServiceTests

ROOT = Path(__file__).resolve().parents[2] / "reckon_crm"


class CheckOutReportTests(VisitServiceTests):
    """The stateful double of the visit tests, with products and follow-ups."""

    def setUp(self):
        super().setUp()
        self.made = []
        self.visit.db_set = lambda key, value, **_kw: self.visit.update({key: value})
        self.service.followup.create = Mock(side_effect=lambda visit, title: self.made.append((visit.followup_type, title)))
        self.service.product_service.clean = Mock(side_effect=lambda rows: rows or [])
        self.reference.lead_name = "Rahim <b>Traders</b>"

    def finish(self, **values):
        self.service.check_in("VISIT-1", 0, 0, 5)
        return self.service.check_out("VISIT-1", "Interested", **values)

    def comment(self):
        return self.reference.add_comment.call_args.args[1]

    def test_summary_and_products_are_saved_and_in_the_comment(self):
        self.finish(meeting_summary=" Met the owner.\nWants <a> demo ", products=[
            {"product_type": "Item", "product": "SKU-1", "product_name": "Soap <1>", "interest_level": "High", "notes": "50 cartons"}])
        self.assertEqual(self.visit.meeting_summary, "Met the owner.\nWants <a> demo")
        self.assertEqual(self.visit.products_of_interest[0]["product"], "SKU-1")
        self.assertIn("Meeting summary: Met the owner.<br>Wants &lt;a&gt; demo", self.comment())
        self.assertIn("Soap &lt;1&gt; (High) - 50 cartons", self.comment())
        self.assertEqual(self.made, [])
        self.assertIsNone(self.visit.followup_type)

    def test_a_follow_up_date_always_creates_something(self):
        self.finish(next_followup_date="2026-09-20")
        self.assertEqual(self.made, [("CRM Task", "Rahim <b>Traders</b>")])
        self.assertIn("Next follow-up: 2026-09-20 (task)", self.comment())

    def test_a_planned_visit_can_be_the_follow_up_and_other_types_are_refused(self):
        with self.assertRaises(ValueError):
            self.finish(next_followup_date="2026-09-20", followup_type="User")
        self.assertEqual(self.visit.status, "Started")
        self.service.check_out("VISIT-1", "Interested", next_followup_date="2026-09-20", followup_type="CRM Field Visit")
        self.assertEqual(self.made[0][0], "CRM Field Visit")
        self.assertIn("(planned visit)", self.comment())

    def test_a_failed_follow_up_leaves_no_comment(self):
        self.service.followup.create.side_effect = PermissionError("no")
        with self.assertRaises(PermissionError):
            self.finish(next_followup_date="2026-09-20")
        self.reference.add_comment.assert_not_called()

    def test_missed_is_for_planned_visits_only(self):
        self.assertEqual(self.service.mark_missed("VISIT-1").status, "Missed")
        self.assertIsNone(self.service.mark_missed("VISIT-1"))


class ProductTests(unittest.TestCase):
    def load(self, company="A", bypass=False, item_hook=True, readable=("SKU-1",)):
        frappe = types.ModuleType("frappe")
        frappe.session = Record(user="me@a.com")
        frappe.PermissionError = PermissionError

        def throw(message, exception=ValueError):
            raise exception(message)

        frappe.throw = throw
        frappe.parse_json = json.loads
        frappe.has_permission = Mock(return_value=True)
        frappe.db = Record(exists=Mock(return_value=True))
        frappe.get_hooks = lambda _name: {"Item": ["x"]} if item_hook else {}
        frappe.get_all = Mock(return_value=["me@a.com", "peer@a.com"])
        frappe.get_list = Mock(side_effect=lambda doctype, **kw: [
            Record(name=n, item_name="Soap", product_name="Soap") for n in readable
            if all(f[0] != "name" or f[2] == n for f in kw["filters"])])
        security = types.ModuleType("reckon_saas_platform.tenant_security")
        security.tenant_company_or_none = lambda user: company
        security.user_can_bypass_tenant = lambda user: bypass
        modules = patch.dict(sys.modules, {"frappe": frappe, "reckon_saas_platform": types.ModuleType("reckon_saas_platform"),
                                           "reckon_saas_platform.tenant_security": security})
        modules.start(); self.addCleanup(modules.stop)
        self.frappe = frappe
        return importlib.reload(importlib.import_module("reckon_crm.services.products"))

    def test_other_companies_products_are_never_offered(self):
        products = self.load()
        self.assertEqual(products.scope_filters("CRM Product"), [["owner", "in", ["me@a.com", "peer@a.com"]]])
        self.assertEqual(products.scope_filters("Item"), [])
        self.assertIsNone(self.load(item_hook=False).scope_filters("Item"))  # nothing scopes Items: show none
        self.assertIsNone(self.load(company=None).scope_filters("CRM Product"))
        self.assertEqual(self.load(company=None, bypass=True).scope_filters("CRM Product"), [])

    def test_rows_are_checked_and_named_by_the_server(self):
        products = self.load()
        row = {"product_type": "Item", "product": "SKU-1", "product_name": "Forged"}
        self.assertEqual(products.clean([row]), [{"product_type": "Item", "product": "SKU-1", "product_name": "Soap",
                                                  "interest_level": "Medium", "notes": ""}])
        self.assertEqual(products.clean(None), [])
        self.assertEqual(products.clean("[]"), [])
        for bad in ([{**row, "product_type": "User"}], [{**row, "interest_level": "Huge"}], [row, row], ["x"], {"a": 1},
                    [{**row, "notes": "x" * 501}], [row] * 31):
            with self.assertRaises(ValueError):
                products.clean(bad)
        with self.assertRaises(PermissionError):
            products.clean([{**row, "product": "OTHER-COMPANY"}])


def load_reminders():
    frappe = types.ModuleType("frappe")
    utils = types.ModuleType("frappe.utils")
    utils.get_datetime = lambda v: v if isinstance(v, datetime) else datetime.fromisoformat(str(v))
    utils.getdate = lambda v: v if type(v) is date else date.fromisoformat(str(v)[:10])
    utils.get_time = lambda v: v if isinstance(v, time) else time.fromisoformat(str(v))
    utils.cint = lambda v: int(v or 0)
    for name in ("escape_html", "get_url_to_form", "now_datetime"):
        setattr(utils, name, lambda *a: None)
    frappe.utils = utils
    with patch.dict(sys.modules, {"frappe": frappe, "frappe.utils": utils}):
        importlib.reload(importlib.import_module("reckon_crm.services.settings"))
        return importlib.reload(importlib.import_module("reckon_crm.services.reminders"))


class ReminderRuleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r = load_reminders()
        cls.live = datetime(2027, 1, 1, 15, 0)

    def kinds(self, moments, started=None, days=12):
        """Every kind the 15-minute job would find over some days, in order."""
        found, now = [], self.live - timedelta(days=2)
        for _ in range(days * 96):
            kind = self.r.reminder_kind(now, *moments, started or self.live)
            if kind and now >= (started or self.live) and (not found or found[-1] != kind):
                found.append(kind)
            now += timedelta(minutes=15)
        return found

    def test_a_task_is_reminded_on_its_day_and_the_next_morning(self):
        day, remind, overdue = self.r.task_moments("2027-01-05 00:00:00")
        self.assertEqual((day, remind, overdue), (date(2027, 1, 5), datetime(2027, 1, 5, 8), datetime(2027, 1, 6, 8)))
        self.assertEqual(self.r.task_moments("2027-01-05 11:00:00")[1], datetime(2027, 1, 5, 10))
        self.assertEqual(self.r.task_moments("2027-01-05 23:59:59")[1], datetime(2027, 1, 5, 17))
        self.assertEqual(self.kinds((day, remind, overdue)), ["Due", "Overdue"])

    def test_nothing_already_late_at_go_live_is_sent(self):
        for due in ("2026-12-01", "2026-12-31", "2026-12-31 18:00:00"):
            self.assertEqual(self.kinds(self.r.task_moments(due)), [], due)
        # Go-live before 08:00: yesterday's tasks were already late, so they stay quiet too.
        self.assertEqual(self.kinds(self.r.task_moments("2026-12-31"), datetime(2027, 1, 1, 7)), [])
        self.assertEqual(self.kinds(self.r.visit_moments("2027-01-01", "09:00:00")), [])

    def test_visits_are_reminded_before_they_start_and_when_nobody_checked_in(self):
        self.assertEqual(self.r.visit_moments("2027-01-05"), (date(2027, 1, 5), datetime(2027, 1, 5, 8), datetime(2027, 1, 5, 17)))
        self.assertEqual(self.r.visit_moments("2027-01-05", "10:00:00", "12:30:00")[1:],
                         (datetime(2027, 1, 5, 9), datetime(2027, 1, 5, 12, 30)))
        self.assertEqual(self.r.visit_moments("2027-01-05", "10:00:00")[2], datetime(2027, 1, 5, 11))

    def test_an_outage_does_not_end_in_a_burst(self):
        moments = self.r.task_moments("2027-01-05")
        self.assertIsNone(self.r.reminder_kind(datetime(2027, 1, 20), *moments, self.live))

    def test_the_key_changes_with_the_due_date_and_the_person_only(self):
        key = self.r.reminder_key("CRM Task", 7, "Due", datetime(2027, 1, 5), "a@x.com")
        self.assertEqual(key, self.r.reminder_key("CRM Task", "7", "Due", datetime(2027, 1, 5), "a@x.com"))
        self.assertNotEqual(key, self.r.reminder_key("CRM Task", 7, "Due", datetime(2027, 1, 6), "a@x.com"))
        self.assertNotEqual(key, self.r.reminder_key("CRM Task", 7, "Due", datetime(2027, 1, 5), "b@x.com"))


class WiringTests(unittest.TestCase):
    def test_jobs_patch_and_doctypes(self):
        hooks = (ROOT / "hooks.py").read_text(encoding="utf-8")
        self.assertIn("reckon_crm.services.reminders.send_reminders", hooks)
        self.assertIn("reckon_crm.services.reminders.mark_missed_visits", hooks)
        patches = (ROOT / "patches.txt").read_text()
        self.assertLess(patches.index("[post_model_sync]"), patches.index("start_reminders"))  # it needs the new fields
        for folder, table in (("crm_visit_product", 1), ("crm_reminder_log", None)):
            meta = json.loads((ROOT / f"reckon_crm/doctype/{folder}/{folder}.json").read_text())
            self.assertEqual(meta.get("istable"), table)
            self.assertEqual(meta["field_order"], [f["fieldname"] for f in meta["fields"]])
        visit = json.loads((ROOT / "reckon_crm/doctype/crm_field_visit/crm_field_visit.json").read_text())
        self.assertEqual(set(visit["field_order"]), {f["fieldname"] for f in visit["fields"]})
        self.assertTrue(all(f.get("read_only") for f in visit["fields"] if f["fieldname"] in
                            ("meeting_summary", "products_of_interest", "followup_type", "followup_name")))


del VisitServiceTests  # imported as a base class only; its own tests run in their own file

if __name__ == "__main__":
    unittest.main()
