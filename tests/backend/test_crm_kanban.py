"""Leads and deals open on a standard Kanban board by status; the lead form tabs are arranged on Desk."""

import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MODULE = ROOT / "reckon_crm" / "reckon_crm"
INDICATORS = {"Blue", "Cyan", "Gray", "Green", "Light Blue", "Orange", "Pink", "Purple", "Red", "Yellow"}


class KanbanTests(unittest.TestCase):
    def board(self, doctype, name):
        path = MODULE / "doctype" / doctype / "kanban_board" / f"{name}.json"
        return json.loads(path.read_text())

    def test_standard_boards_on_status(self):
        for doctype, name, ref, first, last in (
            ("crm_lead", "leads_by_status", "CRM Lead", "New", "Junk"),
            ("crm_deal", "deals_by_status", "CRM Deal", "Qualification", "Lost"),
        ):
            with self.subTest(board=name):
                b = self.board(doctype, name)
                self.assertEqual((b["reference_doctype"], b["field_name"], b["is_standard"], b["module"]),
                                 (ref, "status", "Yes", "Reckon CRM"))
                # Frappe refuses a standard board that is private or not Kanban v2.
                self.assertEqual((b["private"], b["use_kanban_v2"]), (0, 1))
                self.assertEqual(b["kanban_board_name"], b["name"])
                self.assertEqual((b["columns"][0]["column_name"], b["columns"][-1]["column_name"]), (first, last))
                self.assertTrue({c["indicator"] for c in b["columns"]} <= INDICATORS)

    def test_kanban_is_the_default_view(self):
        from reckon_crm import hooks
        self.assertIn("reckon_crm.install.open_leads_and_deals_on_kanban", hooks.after_migrate)
        src = (ROOT / "reckon_crm" / "install.py").read_text()
        self.assertIn('"property": "default_view"', src)
        self.assertIn('"value": "Kanban"', src)

    def test_lead_form_tabs_arranged(self):
        js = (ROOT / "reckon_crm" / "public" / "js" / "reckon_crm_desk.js").read_text()
        self.assertIn("function arrangeReferenceTabs", js)
        self.assertIn('"__details"', js)
        self.assertIn('__("Visits")', js)
        # Person and Others are shown under Details, so a lead is entered on one page.
        self.assertIn('const MERGED_TABS = ["Person", "Others"]', js)
        self.assertIn("tab.set_active = () => details.set_active()", js)
        # Lead Details is one simple form: Lead, Person and Company cards.
        for card in ('["Lead", [', '["Person", [', '["Company", ['):
            self.assertIn(card, js)
        self.assertIn('if (frm.doctype === "CRM Lead") leadSimpleForm(frm, details)', js)
        # Tasks, Notes and Call Logs tabs (with "Log a call") on Lead and Deal, made as real Frappe tabs.
        for label in ('label: "Tasks"', 'label: "Notes"', 'label: "Call Logs", doctype: "CRM Call Log", add: "Log a call"'):
            self.assertIn(label, js)
        # The lead's own company sits in the first card as "Lead Company"; the workspace's company is hidden.
        self.assertIn('["Lead", ["status", "source", "lead_owner", "organization"]]', js)
        self.assertIn('frm.set_df_property("organization", "label", __("Lead Company"))', js)
        self.assertIn('frm.set_df_property("rsa_company", "hidden", 1)', js)
        self.assertIn("layout.make_tab(", js)
        # Their sections sit one level below the tab: directly in it, Frappe hides them (no field inside) and the tab
        # is gone from the second record opened after a page load.
        self.assertIn('tabSection(tab, "reckon-crm-activity")', js)
        self.assertIn('tabSection(visits, "reckon-crm-visits-home")', js)
        self.assertNotRegex(js, r"visible-section[^`]*`\)\.appendTo\((tab|visits)\.wrapper\)")
        self.assertIn("const front = [first, ...activity, visits]", js)
        # Newer Frappe CRM starts the lead with its own Tab Break (no automatic first tab): a Visits tab is made.
        self.assertIn('fieldname: "reckon_visits"', js)
        self.assertIn('telephony_medium: "Manual"', js)


if __name__ == "__main__":
    unittest.main()
