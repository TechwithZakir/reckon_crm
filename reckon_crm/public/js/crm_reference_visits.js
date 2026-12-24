// CRM Lead, CRM Deal and CRM Organization on Desk: a Field Visits section with Schedule visit,
// and the Sales Agent copilot on Leads and Deals. Shared code: reckon_crm_desk.js (window.reckon_crm).
for (const doctype of ["CRM Lead", "CRM Deal", "CRM Organization"]) {
	frappe.ui.form.on(doctype, {
		refresh(frm) {
			if (window.reckon_crm) reckon_crm.refreshReferenceForm(frm);
		},
	});
}
