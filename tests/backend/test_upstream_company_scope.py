"""Frappe CRM's own endpoints never show one Company the rows of another."""

import importlib.util
import re
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]


class Denied(Exception):
    pass


def _raise(message, exc=Exception):
    raise exc(message)


class UpstreamScopeTest(unittest.TestCase):
    def load(self, companies, can_read=True, saas=True):
        """``companies`` None means platform staff."""
        frappe = types.ModuleType("frappe")
        frappe.PermissionError = Denied
        frappe.get_installed_apps = lambda: ["frappe", "crm", *(["reckon_saas_platform"] if saas else [])]
        frappe.whitelist = lambda *a, **k: (lambda fn: fn)
        frappe.throw = _raise
        frappe.session = types.SimpleNamespace(user="me@a.com")
        frappe.get_all = mock.Mock(return_value=["me@a.com", "peer@a.com"])

        def has_permission(*args, throw=False, **kwargs):
            if throw and not can_read:
                raise Denied()
            return can_read

        frappe.has_permission = has_permission
        security = types.ModuleType("reckon_saas_platform.tenant_security")
        security.user_can_bypass_tenant = lambda user: companies is None
        security.get_user_companies = lambda user: companies
        people = [{"name": n} for n in ("me@a.com", "peer@a.com", "other@b.com")]
        crm = {"dashboard": {"get_dashboard": "charts", "get_chart": "chart"},
               "session": {"get_users": (people, people), "get_user_info": people,
                           "get_organizations": [{"name": "O1", "company": "A"}, {"name": "O2", "company": "B"},
                                                 {"name": "O3", "company": None}]},
               "doc": {"get_linked_docs_of_document": ["linked"], "get_assigned_users": ["user"]},
               "assignment_rule": {"get_assignment_rules_list": ["rule"]}}
        modules = {"frappe": frappe, "reckon_saas_platform": types.ModuleType("reckon_saas_platform"),
                   "reckon_saas_platform.tenant_security": security, "crm": types.ModuleType("crm"),
                   "crm.api": types.ModuleType("crm.api")}
        for name, functions in crm.items():
            module = types.ModuleType(f"crm.api.{name}")
            for function, value in functions.items():
                setattr(module, function, mock.Mock(return_value=value))
            modules[f"crm.api.{name}"] = module
        patcher = mock.patch.dict(sys.modules, modules)
        patcher.start()
        self.addCleanup(patcher.stop)
        spec = importlib.util.spec_from_file_location("upstream_under_test", ROOT / "reckon_crm/api/upstream.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def test_a_company_sees_only_its_own(self):
        api = self.load(["A"])
        names = [u["name"] for u in api.get_users()[0]]
        self.assertEqual(names, ["me@a.com", "peer@a.com"])
        self.assertEqual([u["name"] for u in api.get_users()[1]], names)
        self.assertEqual([u["name"] for u in api.get_user_info(["other@b.com"])], names)
        self.assertEqual([o["name"] for o in api.get_organizations()], ["O1"])

    def test_the_old_charts_are_refused(self):
        api = self.load(["A"])
        self.assertRaises(Denied, api.get_dashboard)
        self.assertRaises(Denied, api.get_chart, "total_leads", "number_chart")

    def test_no_company_sees_nothing(self):
        api = self.load([])
        self.assertEqual(api.get_organizations(), [])
        self.assertEqual([u["name"] for u in api.get_users()[0]], ["me@a.com"])
        self.assertRaises(Denied, api.get_dashboard)

    def test_a_record_must_be_readable(self):
        api = self.load(["A"], can_read=False)
        self.assertRaises(Denied, api.get_linked_docs_of_document, "CRM Lead", "L1")
        self.assertRaises(Denied, api.get_assigned_users, "CRM Lead", "L1")
        self.assertEqual(api.get_assignment_rules_list(), [])

    def test_platform_staff_are_unchanged(self):
        api = self.load(None)
        self.assertEqual(api.get_dashboard(), "charts")
        self.assertEqual(api.get_chart("total_leads", "number_chart"), "chart")
        self.assertEqual(len(api.get_users()[0]), 3)
        self.assertEqual(len(api.get_organizations()), 3)

    def test_a_site_without_the_saas_platform_has_no_limit(self):
        api = self.load([], saas=False)
        with mock.patch.dict(sys.modules, {"reckon_saas_platform.tenant_security": None}):  # importing it would fail
            self.assertEqual(api.get_dashboard(), "charts")
            self.assertEqual(len(api.get_users()[0]), 3)
            self.assertEqual(len(api.get_organizations()), 3)

    def test_every_override_points_to_a_function_here(self):
        hooks = (ROOT / "reckon_crm/hooks.py").read_text(encoding="utf-8")
        source = (ROOT / "reckon_crm/api/upstream.py").read_text(encoding="utf-8")
        pairs = re.findall(r'"crm\.api\.[\w.]+\.(\w+)": "reckon_crm\.api\.upstream\.(\w+)"', hooks)
        self.assertEqual(len(pairs), 8)
        for original, ours in pairs:
            self.assertEqual(original, ours)
            self.assertIn(f"@frappe.whitelist()\ndef {ours}(", source)


if __name__ == "__main__":
    unittest.main()
