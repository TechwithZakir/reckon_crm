// CRM Customer Location on Desk: a map with the check-in radius; tap the map or use GPS to set the point.
frappe.ui.form.on("CRM Customer Location", {
	refresh(frm) {
		reckon_crm.refreshLocationForm(frm);
	},
	latitude(frm) {
		reckon_crm.refreshLocationForm(frm);
	},
	longitude(frm) {
		reckon_crm.refreshLocationForm(frm);
	},
	geofence_radius(frm) {
		reckon_crm.refreshLocationForm(frm);
	},
});
