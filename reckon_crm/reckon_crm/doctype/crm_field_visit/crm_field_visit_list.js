// Field Visits list on Desk: status colours, the calendar, and Schedule visit.
frappe.listview_settings["CRM Field Visit"] = {
	add_fields: ["status", "assigned_to", "planned_date", "visit_purpose", "geo_status"],
	get_indicator(doc) {
		return [__(doc.status), reckon_crm.statusColour(doc.status), "status,=," + doc.status];
	},
	onload(listview) {
		listview.page.add_inner_button(__("Calendar"), () => frappe.set_route("List", "CRM Field Visit", "Calendar", "default"));
		listview.page.add_inner_button(__("Map"), () => frappe.set_route("reckon-crm-visit-map"));
		listview.page.add_inner_button(__("My visits today"), () => {
			listview.filter_area.clear(false).then(() => listview.filter_area.add([
				["CRM Field Visit", "assigned_to", "=", frappe.session.user],
				["CRM Field Visit", "planned_date", "=", frappe.datetime.get_today()],
			]));
		});
		if (frappe.model.can_create("CRM Field Visit")) {
			listview.page.set_primary_action(__("Schedule visit"), () => reckon_crm.scheduleVisit(), "add");
		}
	},
};
