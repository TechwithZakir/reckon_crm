"""Reckon CRM: Frappe CRM on the standard Desk, with Field Visits."""

__version__ = "0.4.0"

try:
    from reckon_crm.tenant_overrides import apply as _apply_tenant_overrides

    _apply_tenant_overrides()
except ImportError:
    # Outside a bench (for example unit tests) there is no CRM or Frappe to patch.
    pass
