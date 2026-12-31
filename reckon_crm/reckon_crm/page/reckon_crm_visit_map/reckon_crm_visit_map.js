// Visit Map: where each salesperson checked in on one day. Data: reckon_crm.api.visit_map.day_checkins (read-only, normal
// permissions apply). Only the points saved at check-in and check-out are drawn; nobody is followed between visits.
frappe.pages["reckon-crm-visit-map"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: __("Visit Map"), single_column: true });
	const everyone = { value: "", label: __("All") };
	const day = page.add_field({ fieldname: "day", label: __("Day"), fieldtype: "Date", reqd: 1, default: frappe.datetime.get_today() });
	const salesperson = page.add_field({ fieldname: "salesperson", label: __("Salesperson"), fieldtype: "Select", options: [everyone] });
	const body = $("<main class='rcrm-map-page'></main>").appendTo(page.main);
	const esc = (v) => frappe.utils.escape_html(String(v ?? ""));
	const DESK = "/desk/reckon-crm";
	const COLOURS = ["#2563eb", "#dc2626", "#16a34a", "#9333ea", "#ea580c", "#0891b2", "#be185d", "#4d7c0f", "#475569", "#a16207"];
	const colour = (index) => COLOURS[index % COLOURS.length];
	const link = (doctype, name, label) => `<a href="${esc(`${DESK}/${frappe.router.slug(doctype)}/${encodeURIComponent(name)}`)}">${esc(label || name)}</a>`;
	let map = null, latest = 0;

	function visitText(v) {
		return `${v.checkin_time}${v.checkout_time ? ` – ${v.checkout_time}` : ""}`;
	}

	function list(people) {
		return people.map((p, i) => `<section class="rcrm-map-person"><h3><i style="background:${colour(i)}"></i>${esc(p.name)} <small>${esc(__("{0} visits", [p.visits.length]))}</small></h3>
			<ol>${p.visits.map((v) => `<li><div>${link(v.reference_doctype, v.reference_name, v.title)}</div>
				<small>${link("CRM Field Visit", v.name, visitText(v))} · ${esc(v.checkin ? __(v.geo_status) : __("No location"))}${v.outcome ? ` · ${esc(v.outcome)}` : ""}</small></li>`).join("")}</ol></section>`).join("");
	}

	async function draw(people) {
		const el = body.find(".rcrm-map")[0];
		map = await reckon_crm.drawMap(el, []);
		const L = window.L, bounds = [];
		people.forEach((p, i) => {
			const path = [];
			for (const v of p.visits) {
				if (!v.checkin) continue;
				const at = [v.checkin.lat, v.checkin.lon];
				path.push(at);
				bounds.push(at);
				L.marker(at, { icon: L.divIcon({ className: "", iconSize: [26, 26], html: `<span class="rcrm-map-pin" style="background:${colour(i)}">${v.order}</span>` }) })
					.addTo(map).bindPopup(`<b>${esc(p.name)}</b><br>${link(v.reference_doctype, v.reference_name, v.title)}<br>${esc(visitText(v))} · ${esc(__(v.geo_status))}<br>${link("CRM Field Visit", v.name, __("Open visit"))}`);
			}
			// The order of the visits, not the road taken.
			if (path.length > 1) L.polyline(path, { color: colour(i), weight: 2, dashArray: "4 6", opacity: 0.7 }).addTo(map);
		});
		if (bounds.length > 1) map.fitBounds(bounds, { padding: [32, 32], maxZoom: 16 });
		else if (bounds.length) map.setView(bounds[0], 15);
	}

	function render(d) {
		const known = d.salespersons.some((p) => p.value === salesperson.get_value());
		const now = known ? salesperson.get_value() : "";
		salesperson.df.options = [everyone, ...d.salespersons];
		salesperson.refresh();
		salesperson.set_input(now);
		body.html(`<div class="rcrm-map-grid"><div class="rcrm-map" role="img" aria-label="${esc(__("Map of check-ins"))}"></div>
			<aside>${d.people.length ? list(d.people) : `<p class="text-muted">${esc(__("No check-ins on this day."))}</p>`}</aside></div>
			<p class="text-muted small">${d.limited ? `${esc(__("Only the first 500 check-ins are shown."))} ` : ""}${esc(__("Points are saved only when someone presses Check in or Check out. The dashed line shows the order of the visits, not the road taken."))}</p>`);
		draw(d.people).catch(() => body.find(".rcrm-map").html(`<p class="text-muted">${esc(__("The map could not be loaded."))}</p>`));
	}

	async function refresh() {
		if (!day.get_value()) return;
		const mine = ++latest;
		try {
			const d = await reckon_crm.call("visit_map.day_checkins", { day: day.get_value(), salesperson: salesperson.get_value() || "" }, "GET");
			if (mine === latest) render(d);
		} catch (e) {
			if (mine === latest) body.html(`<p>${esc((e && e.message) || __("Try again."))}</p>`);
		}
	}

	page.set_primary_action(__("Refresh"), refresh, "refresh");
	day.$input.add(salesperson.$input).on("change", () => setTimeout(refresh, 0));
	refresh();
};
