app_name = "reckon_crm"
app_title = "Reckon CRM"
app_publisher = "Reckon CRM Contributors"
app_description = "Field sales extensions for Frappe CRM"
app_email = ""
app_license = "GPL-3.0-or-later"
required_apps = ["crm", "reckon_saas_platform"]

# The Reckon CRM tile on the Desk apps screen, and the landing page for CRM-only tenants.
# Reckon CRM runs on the standard Desk with the Aura theme, like every other module: the tile opens the
# Reckon CRM workspace, and the old Frappe CRM screen (/crm) redirects to the matching Desk page.
from reckon_crm.saas_constants import HOME_ROUTE

app_logo_url = "/assets/reckon_crm/images/reckon-crm.svg"
app_icon_url = app_logo_url
app_icon_title = "Reckon CRM"
app_icon_route = HOME_ROUTE

add_to_apps_screen = [
    {
        "name": "reckon_crm",
        "logo": app_logo_url,
        "title": "Reckon CRM",
        "route": app_icon_route,
        "desk_route": app_icon_route,
        "has_permission": "reckon_crm.desk.can_see_app",
    }
]

from reckon_crm.redirects import WEBSITE_REDIRECTS

website_redirects = WEBSITE_REDIRECTS

# Field Visits on Desk: shared helpers for every Desk page, and the Visits actions on the CRM record forms.
# Bundles: Frappe builds them into content-hashed files, so an update is never hidden by a browser cache.
app_include_js = ["reckon_crm_desk.bundle.js"]
app_include_css = ["reckon_crm_desk.bundle.css"]
doctype_js = {
    "CRM Lead": "public/js/crm_reference_visits.js",
    "CRM Deal": "public/js/crm_reference_visits.js",
    "CRM Organization": "public/js/crm_reference_visits.js",
}
# The Connections tab on Lead, Deal and Organization lists their Field Visits and Customer Locations.
override_doctype_dashboards = {
    "CRM Lead": "reckon_crm.desk.lead_dashboard",
    "CRM Deal": "reckon_crm.desk.deal_dashboard",
    "CRM Organization": "reckon_crm.desk.organization_dashboard",
}

# Frappe CRM's own endpoints read every Company's rows; these add the Company limit (see api/upstream.py).
override_whitelisted_methods = {
    "crm.api.dashboard.get_dashboard": "reckon_crm.api.upstream.get_dashboard",
    "crm.api.dashboard.get_chart": "reckon_crm.api.upstream.get_chart",
    "crm.api.session.get_users": "reckon_crm.api.upstream.get_users",
    "crm.api.session.get_user_info": "reckon_crm.api.upstream.get_user_info",
    "crm.api.session.get_organizations": "reckon_crm.api.upstream.get_organizations",
    "crm.api.doc.get_linked_docs_of_document": "reckon_crm.api.upstream.get_linked_docs_of_document",
    "crm.api.doc.get_assigned_users": "reckon_crm.api.upstream.get_assigned_users",
    "crm.api.assignment_rule.get_assignment_rules_list": "reckon_crm.api.upstream.get_assignment_rules_list",
}

# Registers Reckon CRM as a SaaS module, the same way Distribution and HRMS do.
reckon_saas_modules = [
    "reckon_crm.saas_module.get_module_definition",
]

from reckon_crm.saas_constants import TENANT_OWNED_DOCTYPES  # noqa: E402

before_install = "reckon_crm.install.check_dependencies"
after_install = "reckon_crm.install.after_install"
after_migrate = ["reckon_crm.install.clear_website_cache", "reckon_crm.install.show_lost_reason_on_create_lead",
                 "reckon_crm.install.open_leads_and_deals_on_kanban"]
after_uninstall = "reckon_crm.install.clear_website_cache"

scheduler_events = {
    "cron": {"*/15 * * * *": ["reckon_crm.services.reminders.send_reminders"]},
    "daily": ["reckon_crm.services.reminders.mark_missed_visits"],
}

doc_events = {
    "CRM Task": {
        "validate": "reckon_crm.services.task_sync.guard_task",
        "on_trash": "reckon_crm.services.task_sync.guard_task",
    },
    "Event": {
        "validate": "reckon_crm.services.calendar.guard_event",
        "on_trash": "reckon_crm.services.calendar.guard_event",
    },
}

# Company-scoped CRM records: the platform's tenant rules, same as the other SaaS apps.
_tenant_events = {
    doctype: {
        "before_validate": "reckon_crm.tenancy_hooks.bind_company",
        "validate": [
            "reckon_crm.tenancy_hooks.validate_company_immutable",
            "reckon_crm.tenancy_hooks.validate_owned",
        ],
    }
    for doctype in TENANT_OWNED_DOCTYPES
}
for _doctype, _events in _tenant_events.items():
    doc_events.setdefault(_doctype, {}).update(_events)

has_permission = {
    "Reckon CRM Settings": "reckon_crm.services.settings.administrator_permission",
    "CRM Field Visit": "reckon_crm.utils.permissions.document_permission",
    "CRM Task": "reckon_crm.tenancy_hooks.owner_company_permission",
    "FCRM Note": "reckon_crm.tenancy_hooks.owner_company_permission",
    "CRM Customer Location": "reckon_crm.utils.permissions.document_permission",
    **{
        doctype: "reckon_saas_platform.tenant_security.has_tenant_owned_permission"
        for doctype in TENANT_OWNED_DOCTYPES
    },
}
permission_query_conditions = {
    "CRM Field Visit": "reckon_crm.utils.permissions.query_conditions",
    "CRM Task": "reckon_crm.tenancy_hooks.owner_company_query",
    "FCRM Note": "reckon_crm.tenancy_hooks.owner_company_query",
    "CRM Customer Location": "reckon_crm.utils.permissions.location_query_conditions",
    **{
        doctype: "reckon_saas_platform.tenant_security.get_tenant_owned_query"
        for doctype in TENANT_OWNED_DOCTYPES
    },
}

# Tenant User Assignment access is reconciled by the platform (reckon_saas_platform.team).

