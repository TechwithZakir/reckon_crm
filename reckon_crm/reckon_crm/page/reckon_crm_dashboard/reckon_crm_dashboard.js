// CRM Dashboard: KPIs, leads and deals, the open pipeline, field visits, calls and tasks, in the same look as the
// Accounts Dashboard. Data: reckon_crm.api.dashboard.dashboard_data (read-only, normal permissions apply).
frappe.pages["reckon-crm-dashboard"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: __("CRM Dashboard"), single_column: true });
	const today = frappe.datetime.get_today();
	const from_date = page.add_field({ fieldname: "from_date", label: __("From Date"), fieldtype: "Date", reqd: 1,
		default: frappe.datetime.month_start(frappe.datetime.add_months(today, -5)) });
	const to_date = page.add_field({ fieldname: "to_date", label: __("To Date"), fieldtype: "Date", reqd: 1, default: today });
	const everyone = { value: "", label: __("All") };
	const salesperson = page.add_field({ fieldname: "salesperson", label: __("Salesperson"), fieldtype: "Select", options: [everyone] });
	const territory = page.add_field({ fieldname: "territory", label: __("Territory"), fieldtype: "Select", options: [everyone] });
	const body = $("<main class='rcrm-dash'></main>").appendTo(page.main);

	const esc = (v) => frappe.utils.escape_html(String(v ?? ""));
	const num = (v) => new Intl.NumberFormat().format(Number(v || 0));
	let currency = "BDT";
	const money = (v) => new Intl.NumberFormat(undefined, { style: "currency", currency, maximumFractionDigits: 0 }).format(Number(v || 0));
	const pct = (v, max) => `${max ? Math.max(0, Math.min(100, (Math.abs(v) / max) * 100)) : 0}%`;
	const DESK = "/desk/reckon-crm";
	const link = (doctype, name, label) => name
		? `<a class='rcrm-link' href='${esc(`${DESK}/${frappe.router.slug(doctype)}/${encodeURIComponent(name)}`)}'>${esc(label || name)}</a>` : "-";
	const STATUS_TONE = { Open: "blue", Ongoing: "orange", "On Hold": "gray", Won: "green", Lost: "red",
		Planned: "blue", Started: "orange", Completed: "green", Cancelled: "gray", Missed: "red" };
	const pill = (label, type) => `<span class='rcrm-pill ${STATUS_TONE[type || label] || "gray"}'>${esc(__(label || "-"))}</span>`;
	const COLOURS = ["#2b80e8", "#21a66f", "#f3a522", "#9371dc", "#ef5c68", "#16a7b5", "#8a94a6"];

	function kpi(title, valueText, icon, tone, change, route, note) {
		const cls = change === undefined ? "" : change === null ? "neutral" : change >= 0 ? "positive" : "negative";
		const label = change === undefined ? esc(note || "") : change === null ? __("New")
			: `${change >= 0 ? "&#8593; +" : "&#8595; "}${Number(change).toFixed(1)}% <em>${esc(__("vs previous period"))}</em>`;
		return `<article class='rcrm-kpi rcrm-tone-${tone}' ${route ? `data-route='${esc(route)}' role='link' tabindex='0'` : ""}>
			<div class='rcrm-kpi-icon'>${icon}</div><div class='rcrm-kpi-copy'><div class='rcrm-kpi-label'>${esc(title)}</div>
			<strong>${esc(valueText)}</strong><small class='rcrm-change ${cls}'>${label}</small></div></article>`;
	}

	function legend(items) {
		return `<span class='rcrm-legend'>${items.map(([cls, label]) => `<i class='${cls}'></i>${esc(label)}`).join("")}</span>`;
	}

	function bars(title, rows, series, route) {
		const max = Math.max(1, ...rows.flatMap((r) => series.map(([key]) => Number(r[key] || 0))));
		return `<section class='rcrm-panel rcrm-chart'><header><h2>${esc(title)}</h2>${legend(series.map(([key, label]) => [key, label]))}</header>
			<div class='rcrm-axis'><span>${num(max)}</span><span>${num(Math.round(max / 2))}</span><span>0</span></div>
			<div class='rcrm-bars'>${rows.map((r) => `<div class='rcrm-bar-group' title='${esc(`${r.label}: ${series.map(([k, l]) => `${l} ${r[k] || 0}`).join(", ")}`)}'>
				${series.map(([key]) => `<div class='rcrm-bar ${key}' style='height:${pct(r[key], max)}'></div>`).join("")}<small>${esc(r.label)}</small></div>`).join("")}</div>
			${route ? `<button class='btn btn-link btn-xs rcrm-more' data-route='${esc(route)}'>${esc(__("View All"))}</button>` : ""}</section>`;
	}

	function donut(title, rows, centre, centreLabel, route) {
		const total = rows.reduce((s, r) => s + Number(r.count || 0), 0);
		let offset = 0;
		const stops = rows.map((r, i) => {
			const start = offset;
			offset += total ? (Number(r.count) / total) * 100 : 0;
			return `${COLOURS[i % COLOURS.length]} ${start}% ${offset}%`;
		}).join(", ");
		return `<section class='rcrm-panel'><header><h2>${esc(title)}</h2>${route ? `<button class='btn btn-link btn-xs' data-route='${esc(route)}'>${esc(__("View All"))}</button>` : ""}</header>
			<div class='rcrm-donut-body'><div class='rcrm-donut' style='background:conic-gradient(${stops || "#e8edf4 0 100%"})'><div><strong>${esc(centre ?? num(total))}</strong><small>${esc(centreLabel)}</small></div></div>
			<div class='rcrm-donut-list'>${rows.length ? rows.map((r, i) => `<div><span><i style='background:${COLOURS[i % COLOURS.length]}'></i>${esc(__(r.label))}</span><b>${num(r.count)}</b><small>${total ? Math.round((r.count / total) * 100) : 0}%</small></div>`).join("")
				: `<p class='text-muted'>${esc(__("Nothing in this period."))}</p>`}</div></div></section>`;
	}

	function pipeline(rows) {
		const max = Math.max(1, ...rows.map((r) => Number(r.value || 0)));
		return `<section class='rcrm-panel'><header><h2>${esc(__("Open Opportunities (Deals)"))}</h2><button class='btn btn-link btn-xs' data-route='List|CRM Deal'>${esc(__("View All"))}</button></header>
			<div class='rcrm-rank'>${rows.length ? rows.map((r) => `<div><span>${pill(r.status, r.type)} <small>${num(r.count)}</small></span><b>${esc(money(r.value))}</b><i><em style='width:${pct(r.value, max)}'></em></i></div>`).join("")
				: `<p class='text-muted'>${esc(__("No open deals."))}</p>`}</div></section>`;
	}

	function reps(rows) {
		const max = Math.max(1, ...rows.map((r) => Number(r.won_value || 0)));
		return `<section class='rcrm-panel'><header><h2>${esc(__("Top Sales People"))}</h2></header>
			<div class='rcrm-rank'>${rows.length ? rows.map((r) => `<div><span title='${esc(r.user)}'>${esc(r.name)} <small>${num(r.won)} ${esc(__("won"))} · ${num(r.visits)} ${esc(__("visits"))}</small></span><b>${esc(money(r.won_value))}</b><i><em style='width:${pct(r.won_value, max)}'></em></i></div>`).join("")
				: `<p class='text-muted'>${esc(__("No won deals or completed visits in this period."))}</p>`}</div></section>`;
	}

	function table(title, subtitle, head, rows, empty, route) {
		return `<section class='rcrm-panel rcrm-wide'><header><div><h2>${esc(title)}</h2>${subtitle ? `<p class='rcrm-sub'>${esc(subtitle)}</p>` : ""}</div>
			${route ? `<button class='btn btn-link btn-xs' data-route='${esc(route)}'>${esc(__("View All"))}</button>` : ""}</header>
			<div class='rcrm-table'><table><thead><tr>${head.map((h) => `<th>${esc(h)}</th>`).join("")}</tr></thead><tbody>
			${rows.length ? rows.join("") : `<tr><td colspan='${head.length}' class='text-muted'>${esc(empty)}</td></tr>`}</tbody></table></div></section>`;
	}

	// Results per salesperson or territory. Every number opens the records behind it.
	function team(title, rows, group) {
		const cell = (r, measure, text) => `<td class='rcrm-num'>${Number(r[measure] || 0)
			? `<button class='rcrm-link rcrm-count' data-measure='${measure}' data-group='${group}' data-key='${esc(r.key)}' data-label='${esc(__(r.label))}'>${esc(text ?? num(r[measure]))}</button>` : "0"}</td>`;
		return `<section class='rcrm-panel rcrm-wide'><header><div><h2>${esc(title)}</h2><p class='rcrm-sub'>${esc(__("Press a number to see the records"))}</p></div></header>
			<div class='rcrm-table'><table><thead><tr><th>${esc(group === "salesperson" ? __("Salesperson") : __("Territory"))}</th>
			${[__("Leads"), __("Deals"), __("Won"), __("Won Value"), __("Visits done / planned"), __("Calls"), __("Overdue Tasks")].map((h) => `<th class='rcrm-num'>${esc(h)}</th>`).join("")}</tr></thead><tbody>
			${rows.length ? rows.map((r) => `<tr><td class='rcrm-clip' title='${esc(__(r.label))}'>${esc(__(r.label))}</td>${cell(r, "leads")}${cell(r, "deals")}${cell(r, "won")}
				<td class='rcrm-num'>${esc(money(r.won_value))}</td>${cell(r, "visits", `${num(r.visits_completed)} / ${num(r.visits)}`)}${cell(r, "calls")}${cell(r, "overdue_tasks")}</tr>`).join("")
				: `<tr><td colspan='8' class='text-muted'>${esc(__("Nothing in this period."))}</td></tr>`}</tbody></table></div></section>`;
	}

	const MEASURES = { leads: __("New Leads"), deals: __("New Deals"), won: __("Won Deals"), visits: __("Field Visits"), calls: __("Calls"),
		overdue_tasks: __("Overdue Tasks") };

	function period() {
		return { from_date: from_date.get_value(), to_date: to_date.get_value(), salesperson: salesperson.get_value() || "",
			territory: territory.get_value() || "" };
	}

	async function details(measure, group, key, label) {
		const dialog = new frappe.ui.Dialog({ title: `${MEASURES[measure]}: ${label}`, size: "extra-large" });
		dialog.$body.html(`<p class='text-muted'>${esc(__("Loading…"))}</p>`);
		dialog.show();
		try {
			const d = await frappe.xcall("reckon_crm.api.dashboard.dashboard_details", { measure, ...period(), [group]: key });
			const money_column = d.rows.some((r) => r.amount !== null);
			dialog.$body.html(`${d.total > d.rows.length ? `<p class='text-muted'>${esc(__("Showing {0} of {1}. Choose a shorter period to see the rest.", [d.rows.length, d.total]))}</p>` : ""}
				<div class='rcrm-table'><table><thead><tr>${[__("Date"), __("Record"), __("Status"), ...(money_column ? [__("Value")] : []), __("Salesperson"), __("Territory")].map((h) => `<th>${esc(h)}</th>`).join("")}</tr></thead>
				<tbody>${d.rows.map((r) => `<tr><td>${esc(r.date ? frappe.datetime.str_to_user(r.date) : "")}</td><td class='rcrm-clip'>${link(r.doctype, r.name, r.title)}</td><td>${pill(r.status)}</td>
				${money_column ? `<td>${esc(money(r.amount))}</td>` : ""}<td>${esc(r.person || "-")}</td><td>${esc(r.territory || "-")}</td></tr>`).join("")}</tbody></table></div>`);
			dialog.$body.on("click", "a", () => dialog.hide());
		} catch (e) {
			dialog.$body.html(`<p>${esc((e && e.message) || __("Try again."))}</p>`);
		}
	}

	// The choices come with the data: only people and territories on records this person may open.
	function fillFilters(f) {
		for (const [field, rows, now] of [[salesperson, f.salespersons, f.salesperson], [territory, f.territories, f.territory]]) {
			const known = !now || rows.some((r) => r.value === now);
			field.df.options = [everyone, ...rows.map((r) => ({ value: r.value, label: __(r.label) })), ...(known ? [] : [{ value: now, label: now }])];
			field.refresh();
			field.set_input(now || "");
		}
	}

	function quickActions() {
		return `<section class='rcrm-panel'><header><h2>${esc(__("Quick Actions"))}</h2></header><div class='rcrm-actions'>
			<button data-action='lead'><span>+</span>${esc(__("New Lead"))}</button>
			<button data-action='deal'><span>+</span>${esc(__("New Deal"))}</button>
			<button data-action='visit'><span>&#9673;</span>${esc(__("Schedule Visit"))}</button>
			<button data-action='task'><span>&#10003;</span>${esc(__("New Task"))}</button>
			<button data-route='List|CRM Field Visit|Calendar'><span>&#128197;</span>${esc(__("Visit Calendar"))}</button>
			<button data-route='reckon-crm-visit-map'><span>&#9906;</span>${esc(__("Visit Map"))}</button>
			<button data-route='List|CRM Call Log'><span>&#9742;</span>${esc(__("Call Logs"))}</button></div></section>`;
	}

	function render(d) {
		currency = d.currency || "BDT";
		const k = d.kpis, c = d.comparison;
		fillFilters(d.filters);
		body.html(`
			<div class='rcrm-heading'><div><h1>${esc(__("CRM Dashboard"))}</h1><p>${esc(__("Leads, deals, field visits and calls for your sales team."))}</p></div>
				<div class='rcrm-meta'><span>${esc(frappe.datetime.str_to_user(d.period.from_date))} – ${esc(frappe.datetime.str_to_user(d.period.to_date))}</span>
				<small>${esc(__("Compared with {0} – {1}", [frappe.datetime.str_to_user(d.previous_period.from_date), frappe.datetime.str_to_user(d.previous_period.to_date)]))}</small></div></div>
			<section class='rcrm-kpis'>
				${kpi(__("New Leads"), num(k.leads), "LD", "blue", c.leads, "List|CRM Lead")}
				${kpi(__("New Deals"), num(k.deals), "DL", "purple", c.deals, "List|CRM Deal")}
				${kpi(__("Open Pipeline"), money(k.pipeline), "PL", "gold", undefined, "List|CRM Deal", __("{0} open deals", [num(k.open_deals)]))}
				${kpi(__("Won Value"), money(k.won_value), "WN", "green", c.won_value, "List|CRM Deal", "")}
				${kpi(__("Win Rate"), `${k.win_rate}%`, "WR", "teal", undefined, null, __("{0} won in period", [num(k.won)]))}
				${kpi(__("Field Visits"), `${num(k.visits_completed)} / ${num(k.visits)}`, "FV", "orange", c.visits, "List|CRM Field Visit")}
				${kpi(__("Calls"), num(k.calls), "CL", "red", c.calls, "List|CRM Call Log")}
				${kpi(__("Open Tasks"), num(k.open_tasks), "TK", "gray", undefined, "List|CRM Task", __("{0} overdue", [num(k.overdue_tasks)]))}
			</section>
			<section class='rcrm-grid1'>
				${team(__("Results by Salesperson"), d.by_salesperson, "salesperson")}
				${team(__("Results by Territory"), d.by_territory, "territory")}
			</section>
			<section class='rcrm-grid3'>
				${bars(__("Leads vs Deals"), d.trend, [["leads", __("Leads")], ["deals", __("Deals")], ["won", __("Won")]], "List|CRM Lead")}
				${bars(__("Field Visits"), d.visit_trend, [["planned", __("Planned")], ["completed", __("Completed")]], "List|CRM Field Visit")}
				${bars(__("Calls"), d.call_trend, [["calls", __("Calls")]], "List|CRM Call Log")}
			</section>
			<section class='rcrm-grid3'>
				${donut(__("Lead Status"), d.lead_status, num(k.leads), __("New leads"), "List|CRM Lead")}
				${pipeline(d.pipeline)}
				${donut(__("Lead Sources"), d.lead_sources, null, __("Leads"), "List|CRM Lead Source")}
			</section>
			<section class='rcrm-grid3'>
				${donut(__("Visit Status"), d.visit_status, num(k.visits), __("Visits"), "List|CRM Field Visit")}
				${donut(__("Check-in Verification"), d.geo, null, __("Checked in"), "List|CRM Field Visit")}
				${donut(__("Calls by Type"), d.call_types, num(k.calls), __("Calls"), "List|CRM Call Log")}
			</section>
			<section class='rcrm-grid3 rcrm-grid-actions'>${reps(d.top_reps)}${quickActions()}
				<div class='rcrm-note'><strong>${esc(__("What you see"))}</strong><span>${esc(__("Only records you may open are counted: your company's leads and deals, your or your team's visits and tasks, and calls linked to those leads and deals."))}</span></div>
			</section>
			<section class='rcrm-grid2'>
				${table(__("Upcoming Visits"), __("Planned visits from today"), [__("Date"), __("Record"), __("Purpose"), __("Assigned to")],
					d.upcoming_visits.map((v) => `<tr><td>${link("CRM Field Visit", v.name, `${frappe.datetime.str_to_user(v.date)} ${v.time}`)}</td><td>${link(v.reference_doctype, v.reference_name)}</td><td class='rcrm-clip'>${esc(v.purpose)}</td><td>${esc(v.assigned_to)}</td></tr>`),
					__("No planned visits."), "List|CRM Field Visit")}
				${table(__("Overdue Tasks"), __("{0} open tasks", [num(k.open_tasks)]), [__("Due"), __("Task"), __("Priority"), __("Assigned to")],
					d.overdue_tasks.map((t) => `<tr><td>${esc(frappe.datetime.str_to_user(t.due))}</td><td>${link("CRM Task", t.name, t.title)}</td><td>${esc(__(t.priority || ""))}</td><td>${esc(t.assigned_to || "")}</td></tr>`),
					__("No overdue tasks."), "List|CRM Task")}
			</section>
			<section class='rcrm-grid2'>
				${table(__("Recent Leads"), __("{0} new leads in the period", [num(k.leads)]), [__("Lead"), __("Status"), __("Source"), __("Owner"), __("Created")],
					d.recent_leads.map((l) => `<tr><td>${link("CRM Lead", l.name, l.title)}</td><td>${pill(l.status)}</td><td>${esc(l.source || "-")}</td><td>${esc(l.owner || "-")}</td><td>${esc(frappe.datetime.str_to_user(l.created))}</td></tr>`),
					__("No new leads in this period."), "List|CRM Lead")}
				${table(__("Recent Calls"), __("{0} calls in the period", [num(k.calls)]), [__("When"), __("Type"), __("Status"), __("Record"), __("By")],
					d.recent_calls.map((r) => `<tr><td>${link("CRM Call Log", r.name, r.when)}</td><td>${esc(__(r.type || ""))}</td><td>${esc(__(r.status || ""))}</td><td>${link(r.reference_doctype, r.reference_name)}</td><td>${esc(r.by || "-")}</td></tr>`),
					__("No calls in this period."), "List|CRM Call Log")}
			</section>`);
	}

	let latest = 0;
	async function refresh() {
		const mine = ++latest;
		if (!from_date.get_value() || !to_date.get_value()) return;
		body.html(`<div class='rcrm-empty'><span class='spinner'></span>${esc(__("Loading CRM analytics…"))}</div>`);
		try {
			const data = await frappe.xcall("reckon_crm.api.dashboard.dashboard_data", period());
			if (mine === latest) render(data); // a newer choice is loading otherwise
		} catch (e) {
			if (mine !== latest) return;
			body.html(`<div class='rcrm-empty'><strong>${esc(__("Dashboard unavailable"))}</strong><span>${esc((e && e.message) || __("Try again."))}</span></div>`);
		}
	}

	body.on("click", "[data-route]", function () {
		frappe.set_route(...String($(this).data("route")).split("|"));
	}).on("keydown", "[data-route]", function (e) {
		if (e.key === "Enter") $(this).trigger("click");
	}).on("click", "[data-measure]", function () {
		const { measure, group, key, label } = this.dataset;
		details(measure, group, key, label);
	}).on("click", "[data-action]", function () {
		const action = $(this).data("action");
		if (action === "visit" && window.reckon_crm) return reckon_crm.scheduleVisit();
		frappe.new_doc({ lead: "CRM Lead", deal: "CRM Deal", task: "CRM Task" }[action] || "CRM Lead");
	});
	page.set_primary_action(__("Refresh"), refresh, "refresh");
	from_date.$input.add(to_date.$input).add(salesperson.$input).add(territory.$input).on("change", () => setTimeout(refresh, 0));
	refresh();
};
