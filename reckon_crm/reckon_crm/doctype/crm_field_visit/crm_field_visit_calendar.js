// Field Visits calendar: one entry per visit on its planned date. Rows come through frappe.get_list,
// so the visit permission rules decide what each person sees.
frappe.views.calendar["CRM Field Visit"] = {
	field_map: {
		start: "planned_date",
		end: "planned_date",
		id: "name",
		title: "reference_name",
	},
	// Planned dates are Date fields, so every visit shows as an all-day entry.
	fields: ["status", "assigned_to", "visit_purpose"],
	gantt: false,
	filters: [
		{ fieldtype: "Link", fieldname: "assigned_to", options: "User", label: __("Assigned To") },
		{ fieldtype: "Select", fieldname: "status", options: "\nPlanned\nStarted\nCompleted\nCancelled\nMissed", label: __("Status") },
	],
	get_css_class(data) {
		return { Planned: "info", Started: "warning", Completed: "success", Cancelled: "default", Missed: "danger" }[data.status] || "default";
	},
};
