// CRM Field Visit on Desk: GPS check-in and check-out, the visit map, and the visit actions.
// Shared code: reckon_crm/public/js/reckon_crm_desk.js (window.reckon_crm).
frappe.ui.form.on("CRM Field Visit", {
	setup(frm) {
		reckon_crm.setupVisitForm(frm);
	},
	onload(frm) {
		reckon_crm.setupVisitForm(frm);
	},
	refresh(frm) {
		reckon_crm.refreshVisitForm(frm);
	},
	reference_doctype(frm) {
		if (frm.doc.customer_location) frm.set_value("customer_location", "");
	},
	reference_name(frm) {
		if (frm.doc.customer_location) frm.set_value("customer_location", "");
	},
});
