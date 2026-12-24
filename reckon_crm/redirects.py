"""Old Frappe CRM screen addresses (/crm/...) and the Desk pages that replace them. No Frappe import.

Reckon CRM runs on the standard Desk with the Aura theme. Every /crm link, bookmark and app tile is sent to the
matching Desk page under the Reckon CRM sidebar (``/desk/reckon-crm/...``). Frappe tries the rules in order and
uses the first match, so the list and view rules come before the "one record" rules, and the catch-all is last.
"""

from __future__ import annotations

import re

DESK_HOME = "/desk/reckon-crm"
DASHBOARD = f"{DESK_HOME}/reckon-crm-dashboard"

# Frappe CRM list name in /crm -> the Desk route of its DocType.
LISTS = (
    ("leads", "crm-lead"),
    ("deals", "crm-deal"),
    ("organizations", "crm-organization"),
    ("contacts", "contact"),
    ("notes", "fcrm-note"),
    ("tasks", "crm-task"),
    ("call-logs", "crm-call-log"),
)
# Lists whose records have their own page in /crm (/crm/leads/<name>).
RECORD_PAGES = ("leads", "deals", "organizations", "contacts")

# 302, not 301: a browser keeps a 301 for ever, and these addresses may be wanted back one day.
KANBAN = (("leads", "crm-lead", "Leads by Status"), ("deals", "crm-deal", "Deals by Status"))
STATUS = 302


def _rule(source: str, target: str) -> dict:
    return {"source": source, "target": target, "redirect_http_status": STATUS, "forward_query_parameters": True}


def build_redirects() -> list[dict]:
    rules = [_rule("/crm", DASHBOARD), _rule("/crm/dashboard", DASHBOARD)]
    # Leads and deals open on their status board by default; other views keep the list.
    for old, route, board in KANBAN:
        rules.append(_rule(rf"/crm/{old}/?", f"{DESK_HOME}/{route}/view/kanban/{board.replace(' ', '%20')}"))
        rules.append(_rule(rf"/crm/{old}/view/kanban(/.*)?", f"{DESK_HOME}/{route}/view/kanban/{board.replace(' ', '%20')}"))
    for old, route in LISTS:
        rules.append(_rule(rf"/crm/{old}/view(/.*)?", f"{DESK_HOME}/{route}"))
        rules.append(_rule(rf"/crm/{old}/?", f"{DESK_HOME}/{route}"))
    for old, route in LISTS:
        if old in RECORD_PAGES:
            rules.append(_rule(rf"/crm/{old}/([^/]+)/?.*", rf"{DESK_HOME}/{route}/\1"))
    rules += [
        _rule(r"/crm/visits(/.*)?", f"{DESK_HOME}/crm-field-visit"),
        _rule(r"/crm/visit-settings(/.*)?", f"{DESK_HOME}/reckon-crm-settings"),
        _rule(r"/crm/data-import(/.*)?", f"{DESK_HOME}/data-import"),
        _rule(r"/crm/(.*)", DASHBOARD),
    ]
    return rules


WEBSITE_REDIRECTS = build_redirects()


def resolve(path: str, rules: list[dict] | None = None) -> str | None:
    """Where Frappe sends ``path``, matched the way ``frappe.website.path_resolver.resolve_redirect`` does."""
    path = path.strip("/")
    for rule in rules or WEBSITE_REDIRECTS:
        pattern = rule["source"].strip("/ ") + "$"
        if re.match(pattern, path):
            return re.sub(pattern, rule["target"], path)
    return None
