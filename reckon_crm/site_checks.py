"""End-to-end checks on a real, disposable site (CI): two Companies, their sales people and a sales manager.

``bench --site TEST_SITE execute reckon_crm.site_checks.run``. Refused unless the site has ``allow_tests``: it creates users,
companies and CRM records. Not whitelisted.
"""

import unittest
from datetime import datetime, timedelta
from unittest.mock import patch

import frappe
from frappe.utils import add_days, get_datetime, nowdate

from reckon_crm.api import dashboard, visit_map, visits
from reckon_crm.patches import crm_company_scope
from reckon_crm.saas_constants import MODULE_KEY
from reckon_crm.services import reminders, visit_service

COMPANIES = {"RCRM Check A": "RCA", "RCRM Check B": "RCB"}
PEOPLE = {
    "rep-a@rcrm-check.example.com": ("RCRM Check A", ["Sales User"]),
    "rep2-a@rcrm-check.example.com": ("RCRM Check A", ["Sales User"]),
    "boss-a@rcrm-check.example.com": ("RCRM Check A", ["Sales User", "Sales Manager"]),
    "rep-b@rcrm-check.example.com": ("RCRM Check B", ["Sales User", "Sales Manager"]),
}
REP, REP2, BOSS, OTHER = PEOPLE
PLAN = "RCRM Check"


def make_people():
    # A new install marks the app's patches as done without running them, so the Company field is missing there. Updated
    # sites have it.
    crm_company_scope.execute()
    for name, abbr in COMPANIES.items():
        if not frappe.db.exists("Company", name):
            # Only the row: the chart of accounts and warehouses are not needed here.
            frappe.get_doc({"doctype": "Company", "name": name, "company_name": name, "abbr": abbr, "default_currency": "BDT",
                            "country": "Bangladesh"}).db_insert()
        # As on a real site: an active Reckon CRM subscription gives the company its own roles and permission rows.
        if not frappe.db.exists("SaaS Plan", PLAN):
            frappe.get_doc({"doctype": "SaaS Plan", "plan_name": PLAN, "plan_version": "1", "saas_module": MODULE_KEY, "currency": "BDT",
                            "price": 0, "enabled": 0}).insert(ignore_permissions=True, ignore_mandatory=True)
        if not frappe.db.exists("SaaS Subscription", {"company": name}):
            frappe.get_doc({"doctype": "SaaS Subscription", "company": name, "plan": PLAN, "plan_version": "1", "price": 0,
                            "status": "Active"}).insert(ignore_permissions=True, ignore_mandatory=True)
    for email, (company, roles) in PEOPLE.items():
        if not frappe.db.exists("User", email):
            frappe.get_doc({"doctype": "User", "email": email, "first_name": email.split("@")[0], "send_welcome_email": 0,
                            "user_type": "System User"}).insert(ignore_permissions=True)
        if not frappe.db.exists("Tenant User Assignment", {"user": email}):
            frappe.get_doc({"doctype": "Tenant User Assignment", "user": email, "company": company, "active": 1, "is_default": 1,
                            "role_profile": "Sales User"}).insert(ignore_permissions=True)
        frappe.get_doc("User", email).add_roles(*roles)
    frappe.clear_cache()


class SiteChecks(unittest.TestCase):
    def setUp(self):
        frappe.set_user("Administrator")
        frappe.db.savepoint("site_check")

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback(save_point="site_check")

    def lead(self, user=REP, territory=None):
        frappe.set_user(user)
        lead = frappe.get_doc({"doctype": "CRM Lead", "first_name": f"Lead of {user}", "lead_owner": user, "territory": territory,
                               "status": frappe.db.get_value("CRM Lead Status", {"type": "Open"}, "name")
                               or frappe.db.get_value("CRM Lead Status", {}, "name")}).insert()
        self.assertEqual(lead.company, PEOPLE[user][0])
        return lead

    def product(self, user=REP, code="CHECK-SOAP"):
        frappe.set_user(user)
        return frappe.get_doc({"doctype": "CRM Product", "product_code": code, "product_name": f"{code} name"}).insert().name

    def started(self, lead, user=REP, day=None):
        frappe.set_user(user)
        name = visits.schedule({"reference_doctype": "CRM Lead", "reference_name": lead.name, "visit_purpose": "Check",
                                "planned_date": day or nowdate()})["data"]["name"]
        visits.check_in(name, 23.8, 90.4, 5)
        return name

    def test_1_report_and_follow_up_task(self):
        lead, product = self.lead(), self.product()
        name = self.started(lead)
        self.assertIn(product, [p["product"] for p in visits.search_products("CHECK")["data"]])
        done = visits.check_out(name, "Interested", meeting_summary="Met the owner", next_followup_date=add_days(nowdate(), 3), products=[
            {"product_type": "CRM Product", "product": product, "interest_level": "High", "notes": "50 cartons"}])["data"]
        self.assertEqual((done["status"], done["meeting_summary"]), ("Completed", "Met the owner"))
        self.assertEqual(done["products_of_interest"][0]["product_name"], "CHECK-SOAP name")
        task = frappe.get_doc("CRM Task", done["followup_name"])
        self.assertEqual((task.assigned_to, task.reference_docname, str(task.due_date)[:10]), (REP, lead.name, add_days(nowdate(), 3)))
        self.assertTrue(task.has_permission("write"))
        history = visits.list_visits("CRM Lead", lead.name)["data"][0]
        self.assertEqual((history["meeting_summary"], history["products"][0]["interest_level"]), ("Met the owner", "High"))
        comment = frappe.get_all("Comment", filters={"reference_name": lead.name, "comment_type": "Comment"}, pluck="content")
        self.assertTrue(any("Met the owner" in c and "50 cartons" in c for c in comment), comment)
        task.status = "Done"  # an ordinary task: the person closes and deletes it freely
        task.save()
        task.delete()

    def test_2_follow_up_visit_and_locked_report(self):
        lead = self.lead()
        name = self.started(lead)
        doc = frappe.get_doc("CRM Field Visit", name)
        doc.append("products_of_interest", {"product_type": "CRM Product", "product": self.product(), "interest_level": "Low"})
        with self.assertRaises(frappe.ValidationError):
            doc.save()
        done = visits.check_out(name, "Call back", next_followup_date=nowdate(), followup_type="CRM Field Visit")["data"]
        planned = frappe.get_doc("CRM Field Visit", done["followup_name"])
        self.assertEqual((planned.status, planned.visit_type, planned.assigned_to, planned.reference_name),
                         ("Planned", "Follow-up", REP, lead.name))

    def test_3_other_companies_see_nothing(self):
        lead, product = self.lead(), self.product()
        name = self.started(lead)
        visits.check_out(name, "Interested", products=[{"product_type": "CRM Product", "product": product}])
        theirs = self.started(self.lead(OTHER), OTHER)
        self.assertNotIn(product, [p["product"] for p in visits.search_products("")["data"]])
        with self.assertRaises(frappe.PermissionError):
            visits.check_out(theirs, "Try", products=[{"product_type": "CRM Product", "product": product}])
        with self.assertRaises(frappe.PermissionError):
            visits.list_visits("CRM Lead", lead.name)
        people = {p["user"] for p in visit_map.day_checkins()["data"]["people"]}
        self.assertEqual(people, {OTHER})
        data = dashboard.dashboard_data()
        self.assertEqual({r["key"] for r in data["by_salesperson"]}, {OTHER})
        self.assertEqual({o["value"] for o in data["filters"]["salespersons"]}, {OTHER})
        self.assertEqual(dashboard.dashboard_data(salesperson=REP)["kpis"]["leads"], 0)
        self.assertEqual(dashboard.dashboard_details("leads", salesperson=REP)["total"], 0)

    def test_4_manager_sees_the_team_and_a_rep_their_own_visits(self):
        frappe.set_user("Administrator")
        for area in ("Check North", "Check South"):
            if not frappe.db.exists("CRM Territory", area):
                frappe.get_doc({"doctype": "CRM Territory", "territory_name": area}).insert()
        for user, area in ((REP, "Check North"), (REP2, "Check South")):
            visits.check_out(self.started(self.lead(user, area), user), "Fine")
        won = frappe.db.get_value("CRM Deal Status", {"type": "Won"}, "name")
        frappe.set_user(REP)
        deal = frappe.get_doc({"doctype": "CRM Deal", "deal_owner": REP, "territory": "Check North", "organization": frappe.get_doc(
            {"doctype": "CRM Organization", "organization_name": "Check Org"}).insert().name}).insert()
        frappe.db.set_value("CRM Deal", deal.name, {"status": won, "deal_value": 500, "closed_date": nowdate()})
        frappe.set_user(BOSS)
        data = dashboard.dashboard_data()
        people = {r["key"]: r for r in data["by_salesperson"]}
        self.assertEqual((people[REP]["visits_completed"], people[REP2]["visits_completed"], people[REP]["won_value"]), (1, 1, 500))
        areas = {r["key"]: r for r in data["by_territory"]}
        self.assertEqual((areas["Check North"]["visits"], areas["Check South"]["visits"], areas["Check North"]["won"]), (1, 1, 1))
        for measure in ("leads", "deals", "won", "visits", "calls", "overdue_tasks"):
            for key in (REP, REP2):
                self.assertEqual(dashboard.dashboard_details(measure, salesperson=key)["total"], people.get(key, {}).get(measure, 0), measure)
        north = dashboard.dashboard_data(territory="Check North")
        self.assertEqual({r["key"] for r in north["by_salesperson"]}, {REP})
        self.assertEqual({p["user"] for p in visit_map.day_checkins()["data"]["people"]}, {REP, REP2})
        frappe.set_user(REP2)
        self.assertEqual({p["user"] for p in visit_map.day_checkins()["data"]["people"]}, {REP2})
        self.assertEqual({r["key"]: r["visits"] for r in dashboard.dashboard_data()["by_salesperson"]}[REP], 0)

    def run_job(self, now, started):
        """What send_reminders does, at a chosen time and without its commits. Returns the emails."""
        frappe.set_user("Administrator")
        with patch("frappe.sendmail") as mail:
            for user, items in reminders.collect(now, started).items():
                reminders.remind_person(user, items)
        return [(c.kwargs["recipients"], c.kwargs["message"]) for c in mail.call_args_list]

    def bells(self, user=REP):
        return sorted(frappe.get_all("Notification Log", filters={"for_user": user, "type": "Alert"}, pluck="subject"))

    def test_5_reminders_are_sent_once_and_never_for_old_items(self):
        lead = self.lead()
        noon = get_datetime(f"{add_days(nowdate(), 5)} 12:00:00")
        started = noon - timedelta(days=2)

        def task(title, days):
            frappe.set_user(REP)
            return frappe.get_doc({"doctype": "CRM Task", "title": title, "assigned_to": REP, "due_date": f"{(noon + timedelta(days=days)).date()} 00:00:00",
                                   "reference_doctype": "CRM Lead", "reference_docname": lead.name}).insert().reload()

        task("Old <b>", -4), task("Yesterday", -1), task("Later", 3)
        today = task("Today", 0)
        done = task("Closed", 0)
        done.status = "Done"
        done.save()
        visits.schedule({"reference_doctype": "CRM Lead", "reference_name": lead.name, "visit_purpose": "Check", "planned_date": str(noon.date())})
        before = self.bells()
        mail = self.run_job(noon, started)
        new = self.bells()
        for subject in before:
            new.remove(subject)
        self.assertEqual(len(new), 3, new)
        self.assertEqual((new[0], new[1]), ("Overdue task: Yesterday", "Task due today: Today"))
        self.assertTrue(new[2].startswith("Visit today: "), new)
        self.assertEqual((len(mail), mail[0][0], mail[0][1].count("<li>")), (1, [REP], 3))
        self.assertEqual(self.run_job(noon + timedelta(minutes=15), started), [])
        frappe.set_user(REP)
        today.due_date = f"{(noon + timedelta(days=1)).date()} 00:00:00"  # moved: a new reminder on the new day
        today.save()
        later = self.run_job(noon + timedelta(days=1), started)
        self.assertEqual([m[1].count("Task due today: Today") for m in later], [1])

    def test_6_reminders_stop_at_the_company_border(self):
        lead = self.lead()
        noon = get_datetime(f"{add_days(nowdate(), 5)} 12:00:00")
        frappe.set_user(REP)
        task = frappe.get_doc({"doctype": "CRM Task", "title": "Secret", "assigned_to": REP, "due_date": f"{noon.date()} 00:00:00",
                               "reference_doctype": "CRM Lead", "reference_docname": lead.name}).insert()
        frappe.db.set_value("CRM Task", task.name, "assigned_to", OTHER)
        self.assertEqual(self.run_job(noon, noon - timedelta(days=2)), [])
        self.assertFalse([b for b in self.bells(OTHER) if "Secret" in b])

    def test_7_past_visits_become_missed_from_go_live_on(self):
        lead = self.lead()
        names = [visits.schedule({"reference_doctype": "CRM Lead", "reference_name": lead.name, "visit_purpose": "Check",
                                  "planned_date": add_days(nowdate(), days)})["data"]["name"] for days in (-9, -1, 0)]
        frappe.set_user("Administrator")
        frappe.db.set_value("User", REP, "enabled", 0)
        frappe.db.set_single_value(reminders.SETTINGS, "reminders_from", get_datetime(add_days(nowdate(), -3)))
        reminders.mark_missed_visits()
        self.assertEqual([frappe.db.get_value("CRM Field Visit", n, "status") for n in names], ["Planned", "Missed", "Planned"])
        self.assertEqual(frappe.db.get_value("Event", frappe.db.get_value("CRM Field Visit", names[1], "calendar_event"), "status"), "Cancelled")

    def test_9_visits_with_a_synced_task(self):
        frappe.db.set_single_value(reminders.SETTINGS, "sync_tasks", 1)
        lead = self.lead()
        done, missed = self.started(lead), visits.schedule({"reference_doctype": "CRM Lead", "reference_name": lead.name,
            "visit_purpose": "Check", "planned_date": add_days(nowdate(), -1)})["data"]["name"]
        visits.check_out(done, "Fine")
        frappe.set_user("Administrator")
        visit_service.mark_missed(missed)
        for name, visit_status, task_status in ((done, "Completed", "Done"), (missed, "Missed", "Canceled")):
            status, task = frappe.db.get_value("CRM Field Visit", name, ["status", "crm_task"])
            self.assertEqual((status, frappe.db.get_value("CRM Task", task, "status")), (visit_status, task_status))

    def test_8_go_live_moment_is_kept(self):
        first = reminders.ensure_started()
        self.assertIsInstance(first, datetime)
        self.assertEqual(reminders.ensure_started(), first)
        settings = frappe.get_single(reminders.SETTINGS)
        self.assertEqual((int(settings.send_reminders), int(settings.sync_calendar)), (1, 1))


def run():
    if not frappe.conf.allow_tests:
        frappe.throw("Site checks run only on a test site (allow_tests).")
    make_people()
    frappe.db.commit()
    result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(SiteChecks))
    frappe.set_user("Administrator")
    if not result.wasSuccessful():
        # Short and last, so the tail of the log names every failure. SystemExit: bench re-evaluates on other exceptions.
        for test, trace in [*result.failures, *result.errors]:
            lines = trace.strip().splitlines()
            ours = [f"{line.strip()} {lines[i + 1].strip()}" for i, line in enumerate(lines[:-1]) if "/apps/reckon" in line]
            print("FAILED", test.id().split(".")[-1], *ours[-4:], *lines[-2:], sep="\n  ")
        for user in PEOPLE:
            print(user, sorted(frappe.get_roles(user)), {d: [p for p in ("read", "create", "write") if frappe.has_permission(d, p, user=user)]
                                                        for d in ("CRM Lead", "CRM Product", "CRM Task", "CRM Field Visit")},
                  frappe.defaults.get_user_default("company", user))
        raise SystemExit(1)
