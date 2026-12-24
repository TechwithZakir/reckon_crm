"""Reckon CRM on Desk: /crm redirects, the apps tile, the sidebar and workspace, and the Connections tab (no bench)."""

import ast
import importlib
import json
import sys
import types
import unittest
from pathlib import Path
from typing import ClassVar

ROOT = Path(__file__).resolve().parents[2]
APP = ROOT / "reckon_crm"
sys.path.insert(0, str(ROOT))

from reckon_crm import redirects
from reckon_crm.saas_constants import DESK_DOCTYPES, DESK_WORKSPACES, HOME_ROUTE, WORKSPACE


def hooks_source():
    return (APP / "hooks.py").read_text(encoding="utf-8")


class RedirectTests(unittest.TestCase):
    CASES: ClassVar[dict] = {
        "/crm": "/desk/reckon-crm/reckon-crm-dashboard",
        "/crm/": "/desk/reckon-crm/reckon-crm-dashboard",
        "/crm/dashboard": "/desk/reckon-crm/reckon-crm-dashboard",
        "/crm/leads/view/list": "/desk/reckon-crm/crm-lead",
        "/crm/leads/view/kanban": "/desk/reckon-crm/crm-lead/view/kanban/Leads%20by%20Status",
        "/crm/leads": "/desk/reckon-crm/crm-lead/view/kanban/Leads%20by%20Status",
        "/crm/leads/CRM-LEAD-2026-00001": "/desk/reckon-crm/crm-lead/CRM-LEAD-2026-00001",
        "/crm/deals/view/kanban": "/desk/reckon-crm/crm-deal/view/kanban/Deals%20by%20Status",
        "/crm/deals/CRM-DEAL-2026-00007": "/desk/reckon-crm/crm-deal/CRM-DEAL-2026-00007",
        "/crm/organizations": "/desk/reckon-crm/crm-organization",
        "/crm/organizations/Acme Ltd": "/desk/reckon-crm/crm-organization/Acme Ltd",
        "/crm/contacts/view/list": "/desk/reckon-crm/contact",
        "/crm/contacts/Jane Doe": "/desk/reckon-crm/contact/Jane Doe",
        "/crm/notes/view/list": "/desk/reckon-crm/fcrm-note",
        "/crm/tasks/view/kanban": "/desk/reckon-crm/crm-task",
        "/crm/call-logs/view/list": "/desk/reckon-crm/crm-call-log",
        "/crm/visits": "/desk/reckon-crm/crm-field-visit",
        "/crm/visit-settings": "/desk/reckon-crm/reckon-crm-settings",
        "/crm/notifications": "/desk/reckon-crm/reckon-crm-dashboard",
        "/crm/anything/else": "/desk/reckon-crm/reckon-crm-dashboard",
    }

    def test_every_crm_address_goes_to_its_desk_page(self):
        for old, new in self.CASES.items():
            with self.subTest(old=old):
                self.assertEqual(redirects.resolve(old.split("#")[0]), new)

    def test_other_addresses_are_left_alone(self):
        for path in ("/desk/reckon-crm", "/crm-form/web-form", "/crmx", "/app/crm", "/pricing", "/"):
            with self.subTest(path=path):
                self.assertIsNone(redirects.resolve(path))

    def test_rules_are_temporary_and_keep_the_query(self):
        for rule in redirects.WEBSITE_REDIRECTS:
            self.assertEqual(rule["redirect_http_status"], 302)
            self.assertTrue(rule["forward_query_parameters"])
        self.assertEqual(redirects.WEBSITE_REDIRECTS[-1]["source"], r"/crm/(.*)")  # the catch-all is last

    def test_hooks_use_the_redirects_and_no_crm_page_renderer(self):
        source = hooks_source()
        self.assertIn("website_redirects = WEBSITE_REDIRECTS", source)
        self.assertNotIn("page_renderer", source)
        self.assertFalse((APP / "integrations" / "crm" / "renderer.py").exists())
        self.assertFalse((ROOT / "frontend").exists(), "the Vue /crm extension is retired")


class AppsScreenTests(unittest.TestCase):
    def test_tile_and_landing_open_the_desk_workspace(self):
        self.assertEqual(HOME_ROUTE, "/desk/reckon-crm/reckon-crm-dashboard")
        self.assertEqual(WORKSPACE, "desk/reckon-crm/reckon-crm-dashboard")
        source = hooks_source()
        self.assertIn("app_icon_route = HOME_ROUTE", source)
        self.assertIn('"route": app_icon_route', source)
        self.assertNotIn('"/crm"', source)

    def test_crm_only_tenants_can_open_field_visits_and_the_workspace(self):
        self.assertIn("CRM Field Visit", DESK_DOCTYPES)
        self.assertIn("CRM Customer Location", DESK_DOCTYPES)
        self.assertIn("Reckon CRM", DESK_WORKSPACES)
        from reckon_crm.saas_module import get_module_definition
        self.assertIn("reckon-crm-dashboard", get_module_definition()["desk_pages"])
        # The platform scoping audit needs both a row filter and a permission rule for every opened doctype.
        tree = ast.parse(hooks_source())
        names = {getattr(t, "id", None) for node in ast.walk(tree) if isinstance(node, ast.Assign) for t in node.targets}
        self.assertTrue({"has_permission", "permission_query_conditions"} <= names)
        for doctype in ("CRM Field Visit", "CRM Customer Location"):
            self.assertIn(f'"{doctype}": "reckon_crm.utils.permissions.', hooks_source())


class DeskNavigationTests(unittest.TestCase):
    def setUp(self):
        self.sidebar = json.loads((APP / "reckon_crm" / "sidebar" / "reckon_crm" / "reckon_crm.json").read_text(encoding="utf-8"))
        self.workspace = json.loads((APP / "reckon_crm" / "workspace" / "reckon_crm" / "reckon_crm.json").read_text(encoding="utf-8"))

    def test_sidebar_lists_every_crm_area(self):
        self.assertEqual((self.sidebar["doctype"], self.sidebar["name"], self.sidebar["module"]), ("Sidebar", "Reckon CRM", "Reckon CRM"))
        targets = {item.get("link_to") for item in self.sidebar["items"] if item["type"] == "Link"}
        for doctype in ("CRM Lead", "CRM Deal", "CRM Organization", "Contact", "CRM Task", "CRM Field Visit",
                        "CRM Customer Location", "Reckon CRM Settings"):
            self.assertIn(doctype, targets)
        for item in self.sidebar["items"]:
            self.assertIn(item["type"], ("Link", "Section Break"))
            if item["type"] == "Link":
                self.assertIn(item["link_type"], ("DocType", "Page", "Report", "Workspace", "Dashboard", "URL"))

    def test_workspace_shortcuts_match_its_content(self):
        self.assertEqual(self.workspace["name"], "Reckon CRM")
        labels = {s["label"] for s in self.workspace["shortcuts"]}
        content = json.loads(self.workspace["content"])
        used = {block["data"]["shortcut_name"] for block in content if block["type"] == "shortcut"}
        self.assertEqual(labels, used)
        self.assertIn("Field Visits", labels)

    def test_form_scripts_are_wired(self):
        source = hooks_source()
        self.assertIn('app_include_js = ["reckon_crm_desk.bundle.js"]', source)
        self.assertIn('app_include_css = ["reckon_crm_desk.bundle.css"]', source)
        bundle = (APP / "public" / "js" / "reckon_crm_desk.bundle.js").read_text(encoding="utf-8")
        self.assertIn('import "./reckon_crm_desk.js";', bundle)
        for doctype in ("CRM Lead", "CRM Deal", "CRM Organization"):
            self.assertIn(f'"{doctype}": "public/js/crm_reference_visits.js"', source)
        for path in ("public/js/reckon_crm_desk.js", "public/js/crm_reference_visits.js", "public/css/reckon_crm_desk.bundle.css",
                     "reckon_crm/doctype/crm_field_visit/crm_field_visit.js",
                     "reckon_crm/doctype/crm_customer_location/crm_customer_location.js"):
            self.assertTrue((APP / path).is_file(), path)


class ConnectionsTests(unittest.TestCase):
    def setUp(self):
        frappe = types.ModuleType("frappe")

        class _dict(dict):
            __getattr__ = dict.get

        frappe._dict = _dict
        frappe.session = types.SimpleNamespace(user="a@x.com")
        self.saved = sys.modules.get("frappe")
        sys.modules["frappe"] = frappe
        self.desk = importlib.reload(importlib.import_module("reckon_crm.desk"))

    def tearDown(self):
        if self.saved is None:
            sys.modules.pop("frappe", None)
        else:
            sys.modules["frappe"] = self.saved

    def test_lead_lists_its_visits_and_locations(self):
        data = self.desk.lead_dashboard({"fieldname": "lead", "transactions": [{"label": "Deals", "items": ["CRM Deal"]}]})
        self.assertEqual(data["fieldname"], "lead")  # what CRM already links stays
        self.assertEqual(data["non_standard_fieldnames"]["CRM Field Visit"], "reference_name")
        self.assertEqual(data["dynamic_links"]["reference_name"], ["CRM Lead", "reference_doctype"])
        self.assertEqual([t["label"] for t in data["transactions"]], ["Deals", "Field Sales"])

    def test_deal_and_organization_filter_by_their_own_type(self):
        self.assertEqual(self.desk.deal_dashboard({})["dynamic_links"]["reference_name"][0], "CRM Deal")
        org = self.desk.organization_dashboard(None)
        self.assertEqual(org["dynamic_links"]["reference_name"][0], "CRM Organization")
        self.assertEqual(org["transactions"][-1]["items"], ["CRM Field Visit", "CRM Customer Location"])
        twice = self.desk.organization_dashboard(org)
        self.assertEqual(sum(t["label"] == "Field Sales" for t in twice["transactions"]), 1)


if __name__ == "__main__":
    unittest.main()
