import sys
import types
import unittest

sys.modules.setdefault("frappe", types.ModuleType("frappe"))  # the layout rule needs no site

from reckon_crm.install import LOST_FIELDS, with_lost_reason  # noqa: E402

BASE = [{"name": "lead_section", "columns": [{"name": "c", "fields": ["status"]}]}]


def fields(layout):
    return [f for tab in layout for col in tab["columns"] for f in col["fields"]]


class LostReasonLayoutTests(unittest.TestCase):
    def test_adds_the_lost_fields_once(self):
        layout = with_lost_reason(BASE)
        self.assertTrue(set(LOST_FIELDS) <= set(fields(layout)))
        self.assertEqual(with_lost_reason(layout), layout)

    def test_keeps_a_layout_that_already_has_one(self):
        own = BASE + [{"name": "x", "columns": [{"name": "y", "fields": ["lost_reason"]}]}]
        self.assertEqual(with_lost_reason(own), own)
