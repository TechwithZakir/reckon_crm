"""Reckon CRM SaaS registration constants. No Frappe import."""

MODULE_KEY = "crm"
MODULE_LABEL = "Reckon CRM"
# Reckon CRM's Desk sidebar and workspace are both called "Reckon CRM" (URL segment reckon-crm).
DESK_SIDEBAR = "Reckon CRM"
# The CRM Dashboard page is where people land (like the Accounts Dashboard); the sidebar segment comes first.
# Not "crm-dashboard": that is the Desk route of Frappe CRM's own "CRM Dashboard" DocType, which would win.
DASHBOARD_PAGE = "reckon-crm-dashboard"
WORKSPACE = f"desk/reckon-crm/{DASHBOARD_PAGE}"
HOME_ROUTE = f"/desk/reckon-crm/{DASHBOARD_PAGE}"

ADMIN_ROLE = "Reckon CRM Admin"
USER_ROLE = "Reckon CRM User"
ROLES = (ADMIN_ROLE, USER_ROLE)

MODULE_FEATURES = {"leads": "Leads", "deals": "Deals", "organizations": "Organizations"}

# Company-owned CRM doctypes, scoped to a tenant Company by the platform's rules.
TENANT_OWNED_DOCTYPES = ("CRM Lead", "CRM Deal", "CRM Organization")


def tenant_role(kind: str, company: str) -> str:
    """Per-tenant role name, for example "Reckon CRM Admin - Acme Ltd". kind is "Admin" or "User"."""
    if kind not in {"Admin", "User"}:
        raise ValueError(f"unknown CRM role kind: {kind}")
    return f"Reckon CRM {kind} - {company}"[:140]

DESK_GUARD = True
# Field Visits and Customer Locations are scoped through the CRM record they belong to (has_permission and
# permission_query_conditions in hooks.py), so a CRM-only tenant can open them on Desk.
DESK_DOCTYPES = TENANT_OWNED_DOCTYPES + ("CRM Task", "FCRM Note", "CRM Field Visit", "CRM Customer Location")
DESK_WORKSPACES = ("CRM", DESK_SIDEBAR)
VISIT_MAP_PAGE = "reckon-crm-visit-map"
DESK_PAGES = (DASHBOARD_PAGE, VISIT_MAP_PAGE)
