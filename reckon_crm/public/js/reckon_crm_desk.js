// Reckon CRM on Desk: Field Visit helpers shared by the visit, customer location and CRM record forms.
// The server decides everything (permissions, geofence, status changes); this file only asks it and shows the result.
(function (root) {
	"use strict";

	const API = "reckon_crm.api.";
	const ACTIVE = ["Planned", "Started"];
	const CLOSED = ["Completed", "Cancelled", "Missed"];
	const REFERENCES = ["CRM Lead", "CRM Deal", "CRM Organization"];
	const VISIT_TYPES = ["Customer Visit", "Demo", "Follow-up", "Other"];
	const STATUS_COLOURS = { Planned: "blue", Started: "orange", Completed: "green", Cancelled: "gray", Missed: "red" };
	const DESK = "/desk/reckon-crm";

	// ---- Pure helpers (no Frappe, no DOM): unit-tested in tests/desk ----

	function validCoordinates(latitude, longitude) {
		if ([latitude, longitude].some((v) => v === null || v === undefined || String(v).trim() === "")) return null;
		const lat = Number(latitude), lon = Number(longitude);
		if (!Number.isFinite(lat) || !Number.isFinite(lon) || Math.abs(lat) > 90 || Math.abs(lon) > 180) return null;
		if (lat === 0 && lon === 0) return null; // an empty Float field reads as 0, never a real place here
		return { lat, lon };
	}

	function osmLink(latitude, longitude) {
		const c = validCoordinates(latitude, longitude);
		return c ? `https://www.openstreetmap.org/?mlat=${c.lat}&mlon=${c.lon}#map=17/${c.lat}/${c.lon}` : null;
	}

	// What the person on screen may do with this visit. The server checks the same rules again.
	function visitActions(visit, user, settings) {
		const v = visit || {};
		const mine = !!user && v.assigned_to === user;
		const saved = !!v.name && !v.__islocal;
		const actions = [];
		if (!saved) return actions;
		if (v.status === "Planned" && mine) actions.push("check_in");
		if (v.status === "Started" && mine) actions.push("check_out");
		if (ACTIVE.includes(v.status) && mine) actions.push("check_distance");
		if (v.status === "Planned") actions.push("cancel");
		if (settings && settings.sync_calendar && ACTIVE.includes(v.status) && !v.calendar_event) actions.push("sync_calendar");
		return actions;
	}

	function geoErrorMessage(code) {
		if (code === 1) {
			return "Location access is blocked. Open the site permissions beside the browser address, allow Location, then try again.";
		}
		if (code === 3) return "The location request timed out. Check the device's location services and try again.";
		return "Location is not available. Turn on the device's location services and try again, or continue without location.";
	}

	function distanceText(visit) {
		const v = visit || {};
		if (!v.checkin_time) return "Not checked in";
		if (!v.customer_location || ["Location Unavailable", "Not Checked"].includes(v.geo_status)) return "Not verified";
		return `${Math.round(Number(v.distance_from_customer) || 0)} m`;
	}

	// Map points for a visit: the customer location (with its radius), and where check-in and check-out happened.
	function visitPoints(visit, location) {
		const v = visit || {};
		const points = [];
		const customer = location ? validCoordinates(location.latitude, location.longitude)
			: v.customer_location ? validCoordinates(v.location_latitude, v.location_longitude) : null;
		if (customer) {
			points.push({ kind: "customer", label: (location && location.location_name) || "Customer location", ...customer,
				radius: Number((location && location.geofence_radius) || v.allowed_radius) || 0 });
		}
		const checkin = v.checkin_time && validCoordinates(v.checkin_latitude, v.checkin_longitude);
		if (checkin) points.push({ kind: "checkin", label: "Check-in", ...checkin, radius: 0 });
		const checkout = v.checkout_time && validCoordinates(v.checkout_latitude, v.checkout_longitude);
		if (checkout) points.push({ kind: "checkout", label: "Check-out", ...checkout, radius: 0 });
		return points;
	}

	function statusColour(status) {
		return STATUS_COLOURS[status] || "gray";
	}

	function todayISO(now) {
		const d = now || new Date();
		return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
	}

	// The schedule dialog's values -> the body visits.schedule_many takes (only the fields it accepts).
	function schedulePayload(values, reference) {
		const v = values || {};
		const data = {
			reference_doctype: (reference && reference.doctype) || v.reference_doctype,
			reference_name: (reference && reference.name) || v.reference_name,
			visit_type: v.visit_type || "Customer Visit",
			visit_purpose: (v.visit_purpose || "").trim(),
			planned_date: v.planned_date,
		};
		for (const field of ["planned_start_time", "planned_end_time", "customer_location"]) {
			if (v[field]) data[field] = v[field];
		}
		return data;
	}

	function scheduleUsers(values, user, canAssign) {
		const chosen = (canAssign && Array.isArray(values && values.assigned_users)) ? values.assigned_users.filter(Boolean) : [];
		return chosen.length ? [...new Set(chosen)] : [user];
	}

	const INTEREST_LEVELS = ["High", "Medium", "Low"];
	const INTEREST_COLOURS = { High: "green", Medium: "orange", Low: "gray" };
	const FOLLOWUPS = { "CRM Task": "Task", "CRM Field Visit": "Planned visit" };

	// The check-out dialog's values -> the body visits.check_out takes (without the position).
	function checkOutPayload(values, products) {
		const v = values || {};
		const data = { outcome: (v.outcome || "").trim(), meeting_summary: (v.meeting_summary || "").trim(), notes: v.notes || "",
			next_followup_date: v.next_followup_date || "",
			products: (products || []).map((p) => ({ product_type: p.product_type, product: p.product,
				interest_level: INTEREST_LEVELS.includes(p.interest_level) ? p.interest_level : "Medium", notes: (p.notes || "").trim() })) };
		if (data.next_followup_date) {
			data.followup_type = Object.keys(FOLLOWUPS).find((k) => FOLLOWUPS[k] === v.followup_type) || "CRM Task";
		}
		return data;
	}

	function addProduct(products, product) {
		if (products.some((p) => p.product_type === product.product_type && p.product === product.product)) return products;
		return [...products, { ...product, interest_level: product.interest_level || "Medium", notes: product.notes || "" }];
	}

	const pure = { checkOutPayload, addProduct, INTEREST_LEVELS, validCoordinates, osmLink, visitActions, geoErrorMessage, distanceText, visitPoints, statusColour,
		todayISO, schedulePayload, scheduleUsers, ACTIVE, CLOSED, REFERENCES, VISIT_TYPES, DESK };

	if (typeof module !== "undefined" && module.exports) module.exports = pure;
	if (!root || !root.frappe) {
		if (root) root.reckon_crm = Object.assign(root.reckon_crm || {}, pure);
		return;
	}

	// ---- Desk part ----
	const frappe = root.frappe;
	const __ = root.__ || ((s) => s);
	const esc = (s) => frappe.utils.escape_html(s == null ? "" : String(s));

	async function call(method, args, type) {
		const r = await frappe.call({ method: API + method, args: args || {}, type: type || "POST", freeze: type !== "GET" });
		return r && r.message ? r.message.data : null;
	}

	let contextPromise = null;
	function context() {
		if (!contextPromise) contextPromise = call("visits.context", {}, "GET").catch((e) => { contextPromise = null; throw e; });
		return contextPromise;
	}

	function currentPosition() {
		return new Promise((resolve, reject) => {
			if (!navigator.geolocation) return reject(new Error(__("This device cannot share its location.")));
			navigator.geolocation.getCurrentPosition(
				({ coords }) => resolve({ latitude: coords.latitude, longitude: coords.longitude, accuracy: coords.accuracy }),
				(error) => reject(new Error(__(geoErrorMessage(error && error.code)))),
				{ enableHighAccuracy: true, timeout: 15000, maximumAge: 0 }
			);
		});
	}

	function loadLeaflet() {
		if (root.L && root.L.map) return Promise.resolve(root.L);
		return Promise.all([frappe.require("leaflet.bundle.js"), frappe.require("leaflet.bundle.css")]).then(() => root.L);
	}

	const MARKER = { customer: "#2563eb", checkin: "#16a34a", checkout: "#ea580c", picked: "#7c3aed" };

	// Draw points on a Leaflet map inside `el`. Options: { onPick(lat, lon) } makes a click choose a point.
	async function drawMap(el, points, options) {
		const opts = options || {};
		const L = await loadLeaflet();
		if (el._reckonMap) { el._reckonMap.remove(); el._reckonMap = null; }
		el.innerHTML = "";
		const map = L.map(el, { scrollWheelZoom: false, attributionControl: true });
		el._reckonMap = map;
		L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
			maxZoom: 19, attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
		}).addTo(map);
		const bounds = [];
		for (const p of points) {
			const colour = MARKER[p.kind] || MARKER.picked;
			L.circleMarker([p.lat, p.lon], { radius: 8, color: "#fff", weight: 2, fillColor: colour, fillOpacity: 1 })
				.addTo(map).bindTooltip(esc(p.label));
			bounds.push([p.lat, p.lon]);
			if (p.radius > 0) {
				const circle = L.circle([p.lat, p.lon], { radius: p.radius, color: colour, weight: 1, fillOpacity: 0.08 }).addTo(map);
				bounds.push(...[circle.getBounds().getNorthWest(), circle.getBounds().getSouthEast()].map((b) => [b.lat, b.lng]));
			}
		}
		if (bounds.length > 1) map.fitBounds(bounds, { padding: [24, 24], maxZoom: 17 });
		else if (bounds.length) map.setView(bounds[0], 16);
		else map.setView([23.8103, 90.4125], 11);
		if (opts.onPick) {
			map.on("click", (e) => opts.onPick(Number(e.latlng.lat.toFixed(7)), Number(e.latlng.lng.toFixed(7))));
		}
		setTimeout(() => map.invalidateSize(), 200);
		return map;
	}

	// A panel placed above the form's first section; created once per form and refilled on every refresh.
	function formPanel(frm, key) {
		const id = `reckon-crm-${key}-${frm.doctype.replace(/\W+/g, "-").toLowerCase()}`;
		let $panel = frm.$wrapper.find(`#${id}`);
		if (!$panel.length) {
			$panel = $(`<div id="${id}" class="reckon-crm-panel"></div>`);
			// Top of the first tab (or of the form when it has no tabs). The dashboard's own sections are also
			// `.form-section` and are often hidden, so they are skipped.
			const $layout = $(frm.layout.wrapper);
			const tabs = frm.layout.tabs || [];
			const home = visitsTab(frm.layout) || tabs[0];
			const firstTab = home && ($(home.wrapper).find(".reckon-crm-visits-home")[0] || home.wrapper);
			const $first = $layout.find(".form-page .form-section").not(".form-dashboard-section").first();
			if (firstTab) $(firstTab).prepend($panel);
			else if ($first.length) $first.before($panel);
			else $layout.prepend($panel);
		}
		return $panel;
	}

	function productChips(rows) {
		return `<div class="reckon-crm-chips">${rows.map((p) => `<span class="indicator-pill ${INTEREST_COLOURS[p.interest_level] || "gray"}"
			title="${esc(p.notes || "")}">${esc(p.product_name || p.product)} · ${esc(__(p.interest_level))}</span>${p.notes ? `<small>${esc(p.notes)}</small>` : ""}`).join("")}</div>`;
	}

	// ---- CRM Field Visit form ----

	async function refreshVisitForm(frm) {
		const doc = frm.doc;
		const $panel = formPanel(frm, "visit");
		if (doc.__islocal) { $panel.empty().hide(); return; }
		$panel.show();
		let ctx = {};
		try { ctx = await context(); } catch (e) { ctx = {}; }
		const user = frappe.session.user;
		const actions = visitActions(doc, user, ctx && ctx.settings);
		let location = null;
		if (doc.customer_location && !doc.checkin_time) {
			try {
				location = (await frappe.db.get_value("CRM Customer Location", doc.customer_location,
					["location_name", "latitude", "longitude", "geofence_radius"])).message;
			} catch (e) { location = null; }
		}
		const rows = [
			[__("Status"), `<span class="indicator-pill ${statusColour(doc.status)}">${esc(__(doc.status))}</span>`],
			[__("Check-in verification"), esc(__(doc.geo_status || "Not Checked"))],
			[__("Distance at check-in"), esc(distanceText(doc))],
		];
		if (doc.checkin_time) rows.push([__("Checked in"), `${esc(frappe.datetime.str_to_user(doc.checkin_time))} · ${esc(doc.checkin_by)}`]);
		if (doc.checkout_time) {
			rows.push([__("Checked out"), `${esc(frappe.datetime.str_to_user(doc.checkout_time))} · ${esc(doc.checkout_by)}`]);
			rows.push([__("Duration"), `${esc(doc.duration_minutes)} ${esc(__("minutes"))}`]);
			rows.push([__("Check-out verification"), esc(__(doc.checkout_geo_status || ""))]);
		}
		if (doc.status === "Completed" && doc.outcome) rows.push([__("Outcome"), esc(doc.outcome)]);
		if (doc.next_followup_date) {
			const label = `${frappe.datetime.str_to_user(doc.next_followup_date)}${doc.followup_type ? ` · ${__(FOLLOWUPS[doc.followup_type])}` : ""}`;
			rows.push([__("Next follow-up"), doc.followup_name ? `<a href="${esc(`${DESK}/${frappe.router.slug(doc.followup_type)}/${encodeURIComponent(doc.followup_name)}`)}">${esc(label)}</a>` : esc(label)]);
		}
		const report = (doc.meeting_summary ? `<div class="reckon-crm-report"><b>${esc(__("Meeting summary"))}</b><p>${esc(doc.meeting_summary)}</p></div>` : "")
			+ ((doc.products_of_interest || []).length ? `<div class="reckon-crm-report"><b>${esc(__("Products of interest"))}</b>${productChips(doc.products_of_interest)}</div>` : "");
		let note = "";
		if (ACTIVE.includes(doc.status) && doc.assigned_to !== user) {
			note = __("Only {0} can check in or check out this visit.", [esc(doc.assigned_to)]);
		} else if (ACTIVE.includes(doc.status)) {
			note = __("Your location is read only when you press a location button. Outside the radius, or without location, the visit is saved as not verified. A browser's location cannot prove presence.");
		} else if (CLOSED.includes(doc.status)) {
			note = __("This visit is closed and cannot be changed.");
		}
		const points = visitPoints(doc, location);
		$panel.html(`
			<div class="reckon-crm-card">
				<dl class="reckon-crm-facts">${rows.map(([k, v]) => `<div><dt>${esc(k)}</dt><dd>${v}</dd></div>`).join("")}</dl>
				${report}
				${note ? `<p class="reckon-crm-note">${note}</p>` : ""}
				<div class="reckon-crm-preview"></div>
				${points.length ? `<div class="reckon-crm-map" role="img" aria-label="${esc(__("Visit map"))}"></div>
					<div class="reckon-crm-legend">${points.map((p) => `<span class="reckon-crm-dot ${p.kind}"></span>${esc(__(p.label))}`).join(" ")}</div>`
					: `<p class="reckon-crm-note">${esc(__("No customer location on this visit, so check-in cannot be verified against a geofence."))}</p>`}
			</div>`);
		if (points.length) drawMap($panel.find(".reckon-crm-map")[0], points).catch(() => {});

		const group = __("Visit");
		if (actions.includes("check_in")) {
			frm.add_custom_button(__("Check in"), () => checkIn(frm), null).addClass("btn-primary reckon-crm-checkin");
			frm.add_custom_button(__("Check in without location"), () => checkIn(frm, true), group);
		}
		if (actions.includes("check_out")) {
			frm.add_custom_button(__("Check out"), () => checkOut(frm), null).addClass("btn-primary reckon-crm-checkout");
		}
		if (actions.includes("check_distance")) frm.add_custom_button(__("Check distance"), () => checkDistance(frm), group);
		if (actions.includes("sync_calendar")) frm.add_custom_button(__("Add to calendar"), () => runAction(frm, "visits.sync_calendar"), group);
		if (actions.includes("cancel")) {
			frm.add_custom_button(__("Cancel visit"), () => frappe.confirm(__("Cancel this planned visit?"),
				() => runAction(frm, "visits.cancel")), group);
		}
		if (doc.status === "Missed") {
			frm.add_custom_button(__("Schedule again"), () => scheduleVisit({ doctype: doc.reference_doctype,
				name: doc.reference_name, location: doc.customer_location })).addClass("btn-primary");
		}
		if (doc.reference_doctype && doc.reference_name) {
			frm.add_custom_button(__("Open {0}", [__(doc.reference_doctype)]),
				() => frappe.set_route("Form", doc.reference_doctype, doc.reference_name), group);
		}
	}

	async function runAction(frm, method, args) {
		try {
			await call(method, { name: frm.doc.name, ...(args || {}) });
		} catch (e) {
			return false; // frappe.call already showed the server's message.
		}
		await frm.reload_doc();
		return true;
	}

	async function withPosition(withoutLocation) {
		if (withoutLocation) return {};
		frappe.show_alert({ message: __("Reading your location…"), indicator: "blue" });
		return currentPosition();
	}

	async function checkIn(frm, withoutLocation) {
		let position;
		try { position = await withPosition(withoutLocation); } catch (e) { return offerWithout(frm, e.message, () => checkIn(frm, true)); }
		if (await runAction(frm, "visits.check_in", position)) frappe.show_alert({ message: __("Checked in"), indicator: "green" });
	}

	function offerWithout(frm, message, retryWithout) {
		frappe.confirm(`${esc(message)}<br><br>${esc(__("Continue without location? The visit will be saved as not verified."))}`,
			retryWithout);
	}

	async function checkDistance(frm) {
		let position;
		try { position = await currentPosition(); } catch (e) { frappe.msgprint(esc(e.message)); return; }
		try {
			const result = await call("geo.preview", { name: frm.doc.name, ...position });
			const distance = result.distance_from_customer == null ? __("Distance not available") : `${Math.round(result.distance_from_customer)} m`;
			const allowed = result.allowed_radius ? `${result.allowed_radius} m` : __("not set");
			formPanel(frm, "visit").find(".reckon-crm-preview").html(
				`<p class="reckon-crm-note"><b>${esc(__("Now"))}:</b> ${esc(__(result.geo_status))} · ${esc(distance)} · ${esc(__("allowed"))} ${esc(allowed)}</p>`);
		} catch (e) { /* message shown */ }
	}

	// Products of interest inside the check-out dialog: search, tap to add, then an interest level and a note per product.
	// Plain controls instead of Frappe's grid, which is hard to use on a phone. Returns a function giving the chosen rows.
	function productPicker($box) {
		let chosen = [], found = [], timer = null, asked = 0;
		$box.html(`<div class="reckon-crm-picker"><label class="control-label">${esc(__("Products of interest"))}</label>
			<input type="search" class="form-control input-sm" autocomplete="off" placeholder="${esc(__("Search products to add"))}" aria-label="${esc(__("Search products to add"))}">
			<div class="reckon-crm-found"></div><div class="reckon-crm-chosen"></div></div>`);
		const $found = $box.find(".reckon-crm-found"), $chosen = $box.find(".reckon-crm-chosen"), $input = $box.find("input");
		const levels = (now) => INTEREST_LEVELS.map((l) => `<option value="${l}" ${l === now ? "selected" : ""}>${esc(__(l))}</option>`).join("");
		function draw() {
			$chosen.html(chosen.map((p, i) => `<div class="reckon-crm-product" data-index="${i}"><b>${esc(p.product_name || p.product)}</b>
				<select class="form-control input-xs" aria-label="${esc(__("Interest"))}">${levels(p.interest_level)}</select>
				<input type="text" class="form-control input-xs" maxlength="500" value="${esc(p.notes)}" placeholder="${esc(__("Note"))}" aria-label="${esc(__("Note"))}">
				<button type="button" class="btn btn-xs btn-default" aria-label="${esc(__("Remove"))}">&times;</button></div>`).join(""));
		}
		async function look() {
			const mine = ++asked;
			let rows = [];
			try { rows = await call("visits.search_products", { search: $input.val() || "" }, "GET") || []; } catch (e) { rows = []; }
			if (mine !== asked) return; // a newer search is on its way
			found = rows;
			$found.html(found.length ? found.map((p, i) => `<button type="button" class="btn btn-xs btn-default" data-index="${i}">+ ${esc(p.product_name)}</button>`).join("")
				: `<span class="text-muted small">${esc(__("No products found."))}</span>`);
		}
		$input.on("focus", () => { if (!asked) look(); }).on("input", () => { clearTimeout(timer); timer = setTimeout(look, 250); })
			.on("keydown", (e) => { if (e.key === "Enter") e.preventDefault(); });
		$found.on("click", "button", (e) => { chosen = addProduct(chosen, found[$(e.currentTarget).data("index")]); draw(); });
		const rowOf = (e) => $(e.target).closest(".reckon-crm-product").data("index");
		$chosen.on("change", "select", (e) => { chosen[rowOf(e)].interest_level = e.target.value; })
			.on("input", "input", (e) => { chosen[rowOf(e)].notes = e.target.value; })
			.on("click", "button", (e) => { chosen.splice(rowOf(e), 1); draw(); });
		return () => chosen;
	}

	function checkOut(frm) {
		const d = new frappe.ui.Dialog({
			title: __("Check out"),
			fields: [
				{ fieldname: "outcome", fieldtype: "Data", label: __("Outcome"), reqd: 1, length: 140 },
				{ fieldname: "meeting_summary", fieldtype: "Small Text", label: __("Meeting summary"),
					description: __("Who you met, what was discussed and what was agreed.") },
				{ fieldname: "products", fieldtype: "HTML" },
				{ fieldname: "notes", fieldtype: "Small Text", label: __("Other notes") },
				{ fieldname: "next_followup_date", fieldtype: "Date", label: __("Next follow-up") },
				{ fieldname: "followup_type", fieldtype: "Select", label: __("Create the follow-up as"), depends_on: "eval:doc.next_followup_date",
					options: Object.values(FOLLOWUPS).join("\n"), default: FOLLOWUPS["CRM Task"] },
				{ fieldname: "help", fieldtype: "HTML", options: `<p class="text-muted small">${esc(__("A completed visit is final: the report and follow-up date cannot be changed afterwards."))}</p>` },
			],
			primary_action_label: __("Complete with location"),
			primary_action: (values) => finish(values, false),
			secondary_action_label: __("Complete without location"),
			secondary_action: () => {
				const values = d.get_values();
				if (values) finish(values, true);
			},
		});
		const products = productPicker(d.fields_dict.products.$wrapper);
		async function finish(values, withoutLocation) {
			if ((values.outcome || "").length > 140) { frappe.msgprint(__("Keep the outcome to 140 characters.")); return; }
			let position = {};
			try { position = await withPosition(withoutLocation); } catch (e) {
				return frappe.confirm(`${esc(e.message)}<br><br>${esc(__("Complete without location? The check-out will be saved as not verified."))}`,
					() => finish(values, true));
			}
			if (await runAction(frm, "visits.check_out", { ...checkOutPayload(values, products()), ...position })) {
				d.hide();
				frappe.show_alert({ message: values.next_followup_date ? __("Visit completed and follow-up created") : __("Visit completed"), indicator: "green" });
			}
		}
		d.show();
	}

	function setupVisitForm(frm) {
		if (frm.doc.__islocal) {
			if (!frm.doc.planned_date) frm.set_value("planned_date", frappe.datetime.get_today());
			if (!frm.doc.assigned_to) frm.set_value("assigned_to", frappe.session.user);
		}
		frm.set_query("customer_location", () => ({
			filters: { reference_doctype: frm.doc.reference_doctype || "", reference_name: frm.doc.reference_name || "" },
		}));
	}

	// ---- CRM Customer Location form ----

	async function refreshLocationForm(frm) {
		const $panel = formPanel(frm, "location");
		$panel.html(`<div class="reckon-crm-card">
			<div class="reckon-crm-map" role="img" aria-label="${esc(__("Customer location map"))}"></div>
			<p class="reckon-crm-note">${esc(__("Tap the map to set this location, or use your current position. The circle is the check-in radius."))}</p>
		</div>`);
		const c = validCoordinates(frm.doc.latitude, frm.doc.longitude);
		const points = c ? [{ kind: "customer", label: frm.doc.location_name || __("Customer location"), ...c,
			radius: Number(frm.doc.geofence_radius) || 0 }] : [];
		const canWrite = frm.perm && frm.perm[0] && frm.perm[0].write;
		drawMap($panel.find(".reckon-crm-map")[0], points, canWrite ? {
			onPick: (lat, lon) => { frm.set_value("latitude", lat); frm.set_value("longitude", lon); },
		} : {}).catch(() => {});
		if (canWrite) {
			frm.add_custom_button(__("Use my current location"), async () => {
				try {
					const p = await currentPosition();
					await frm.set_value("latitude", Number(p.latitude.toFixed(7)));
					await frm.set_value("longitude", Number(p.longitude.toFixed(7)));
				} catch (e) { frappe.msgprint(esc(e.message)); }
			});
		}
		const link = osmLink(frm.doc.latitude, frm.doc.longitude);
		if (link && !frm.doc.__islocal) frm.add_custom_button(__("Open in OpenStreetMap"), () => window.open(link, "_blank", "noopener"));
		if (frm.doc.reference_doctype && frm.doc.reference_name && !frm.doc.__islocal) {
			frm.add_custom_button(__("Schedule visit here"), () => scheduleVisit({ doctype: frm.doc.reference_doctype,
				name: frm.doc.reference_name, location: frm.doc.name }));
		}
	}

	// ---- Schedule visit (from a CRM record, a location, or the Field Visit list) ----

	async function scheduleVisit(reference) {
		let ctx;
		try { ctx = await context(); } catch (e) { return; }
		if (!ctx.can_create) { frappe.msgprint(__("You cannot schedule visits.")); return; }
		const fixed = reference && reference.doctype && reference.name ? reference : null;
		const fields = [];
		if (fixed) {
			fields.push({ fieldname: "reference_html", fieldtype: "HTML",
				options: `<p><b>${esc(__(fixed.doctype))}</b>: ${esc(fixed.name)}</p>` });
		} else {
			fields.push(
				{ fieldname: "reference_doctype", fieldtype: "Select", label: __("CRM record type"), options: REFERENCES.join("\n"),
					default: "CRM Lead", reqd: 1, onchange: () => { d.set_value("reference_name", ""); d.set_value("customer_location", ""); } },
				{ fieldname: "reference_name", fieldtype: "Dynamic Link", label: __("CRM record"), options: "reference_doctype", reqd: 1,
					onchange: () => d.set_value("customer_location", "") });
		}
		const refOf = () => fixed || { doctype: d.get_value("reference_doctype"), name: d.get_value("reference_name") };
		fields.push(
			{ fieldname: "visit_type", fieldtype: "Select", label: __("Visit type"), options: VISIT_TYPES.join("\n"), default: "Customer Visit", reqd: 1 },
			{ fieldname: "planned_date", fieldtype: "Date", label: __("Date"), default: frappe.datetime.get_today(), reqd: 1 },
			{ fieldname: "col1", fieldtype: "Column Break" },
			{ fieldname: "planned_start_time", fieldtype: "Time", label: __("Start time") },
			{ fieldname: "planned_end_time", fieldtype: "Time", label: __("End time") },
			{ fieldname: "sec1", fieldtype: "Section Break" },
			{ fieldname: "customer_location", fieldtype: "Link", label: __("Customer location"), options: "CRM Customer Location",
				default: fixed && fixed.location,
				description: __("Without a location the check-in cannot be verified."),
				get_query: () => ({ filters: { reference_doctype: refOf().doctype || "", reference_name: refOf().name || "" } }) },
		);
		if (ctx.can_assign) {
			fields.push({ fieldname: "assigned_users", fieldtype: "MultiSelectList", label: __("Assign to (up to 25)"),
				default: [frappe.session.user],
				get_data: async (txt) => {
					const ref = refOf();
					if (!ref.doctype || !ref.name) return [];
					const users = await call("visits.assignees", { reference_doctype: ref.doctype, reference_name: ref.name, search: txt || "" }, "GET");
					return (users || []).map((u) => ({ value: u.name, description: u.full_name || u.name }));
				} });
		}
		fields.push(
			{ fieldname: "visit_purpose", fieldtype: "Small Text", label: __("Purpose"), reqd: 1 },
			{ fieldname: "sync_note", fieldtype: "HTML", options: `<p class="text-muted small">${esc(__("Calendar sync: {0} · Task sync: {1}",
				[ctx.settings && ctx.settings.sync_calendar ? __("On") : __("Off"), ctx.settings && ctx.settings.sync_tasks ? __("On") : __("Off")]))}</p>` },
		);
		const d = new frappe.ui.Dialog({
			title: __("Schedule visit"),
			fields,
			size: "large",
			primary_action_label: __("Schedule visit"),
			primary_action: async (values) => {
				const users = scheduleUsers(values, frappe.session.user, ctx.can_assign);
				if (users.length > 25) { frappe.msgprint(__("Choose at most 25 people.")); return; }
				try {
					const visits = await call("visits.schedule_many", { data: schedulePayload(values, fixed), users });
					d.hide();
					frappe.show_alert({ message: __("{0} visit(s) scheduled", [visits.length]), indicator: "green" });
					if (visits.length === 1) frappe.set_route("Form", "CRM Field Visit", visits[0].name);
					else if (root.cur_frm && fixed) root.cur_frm.reload_doc();
					else frappe.set_route("List", "CRM Field Visit");
				} catch (e) { /* message shown */ }
			},
		});
		d.show();
		return d;
	}

	// ---- CRM Lead / Deal / Organization forms ----

	// Lead, Deal and Organization: Frappe's automatic first tab (the fields before the first Tab Break, plus the
	// Connections dashboard) holds the Visits section, so it is named "Visits" and moved last, and the doctype's own
	// "Details" tab comes first and opens by default. Done once per form layout; the tabs array is reordered too, so
	// Frappe opens the new first tab when another record is loaded into the same form.
	const MERGED_TABS = ["Person", "Others"];

	// The lead's Details page as one simple form: Lead, Person and Company cards, two columns each. Fields are moved,
	// not copied, so everything Frappe does with them (depends_on, mandatory, saving) still works. Fields not listed
	// (Sales Agent, the series, and anything a site adds) stay below in their own sections; a section the move left
	// with nothing to show is hidden. Wide fields take the full row.
	const LEAD_CARDS = [
		["Lead", ["status", "source", "lead_owner", "organization"]],
		["Person", ["salutation", "first_name", "middle_name", "last_name", "lead_name", "email", "mobile_no", "phone",
			"gender", "job_title"]],
		["Company", ["website", "industry", "territory", "no_of_employees", "annual_revenue", "linkedin",
			"twitter", "facebook", "organization_logo", "company_description"]],
	];
	const WIDE_FIELDS = ["organization_logo", "company_description"];

	// On the lead form the lead's own company is "Lead Company". The workspace's company (rsa_company) is filled in by
	// the server and read-only for everyone, so it is hidden: two "company" fields side by side were confusing.
	function leadCompanyFields(frm) {
		if (frm.doctype !== "CRM Lead") return;
		if (frm.fields_dict.organization) frm.set_df_property("organization", "label", __("Lead Company"));
		if (frm.fields_dict.rsa_company) frm.set_df_property("rsa_company", "hidden", 1);
	}

	function leadSimpleForm(frm, details) {
		const moved = new Set(["rsa_company"]); // hidden here, so its section counts as empty
		const $cards = $(`<div class="reckon-crm-cards"></div>`).prependTo(details.wrapper);
		for (const [title, fields] of LEAD_CARDS) {
			const present = fields.filter((f) => frm.fields_dict[f] && frm.fields_dict[f].$wrapper);
			if (!present.length) continue;
			const $card = $(`<div class="form-section card-section visible-section reckon-crm-card">
				<div class="section-head">${esc(__(title))}</div><div class="section-body"><div class="reckon-crm-grid"></div></div></div>`)
				.appendTo($cards);
			const $grid = $card.find(".reckon-crm-grid");
			for (const f of present) {
				frm.fields_dict[f].$wrapper.toggleClass("reckon-crm-wide", WIDE_FIELDS.includes(f)).appendTo($grid);
				moved.add(f);
			}
		}
		details.wrapper.find(".reckon-crm-merged-head").remove();
		// Hide a section whose remaining fields are all hidden by definition (the series, hidden flags).
		for (const section of frm.layout.sections || []) {
			if (!section.wrapper || $.contains($cards[0], section.wrapper[0])) continue;
			const left = (section.fields_list || []).filter((c) => c.df && !moved.has(c.df.fieldname) && !c.df.hidden
				&& !["Column Break", "Section Break", "Tab Break"].includes(c.df.fieldtype));
			if (!left.length && $(details.wrapper).has(section.wrapper).length) section.wrapper.addClass("reckon-crm-emptied");
		}
	}

	// The tab that holds the Visits section: Frappe's automatic first tab when the doctype starts with fields (renamed
	// "Visits"), or a "Visits" tab made here when the doctype starts with its own Tab Break (newer Frappe CRM).
	function visitsTab(layout) {
		return (layout.tabs || []).find((t) => t.df && ["__details", "reckon_visits"].includes(t.df.fieldname));
	}

	// A section for a tab made here, holding a list and no Frappe field. On every refresh Frappe marks a section that
	// sits directly in a tab and has no field as empty, and then hides the tab: the tabs showed on the first record
	// opened after a page load and were gone on the next one. One level down, Frappe leaves the section alone.
	function tabSection(tab, cls) {
		const $section = $(`<div class="form-section card-section visible-section ${cls}"></div>`);
		$(`<div class="reckon-crm-tab-body"></div>`).append($section).appendTo(tab.wrapper);
		return $section;
	}

	function arrangeReferenceTabs(frm) {
		const layout = frm.layout;
		if (!layout || !layout.tabs || !layout.tabs.length || layout.__reckonTabs) return;
		layout.__reckonTabs = true;
		let visits = layout.tabs.find((t) => t.df && t.df.fieldname === "__details");
		const visitsWasActive = !!(visits && visits.is_active());
		if (visits) {
			visits.label = __("Visits");
			visits.tab_link.find(".nav-link").text(__("Visits"));
		} else if (layout.make_tab) {
			const { section, current_tab } = layout;
			visits = layout.make_tab({ fieldtype: "Tab Break", fieldname: "reckon_visits", label: __("Visits") });
			layout.section = section;
			layout.current_tab = current_tab;
			// A visible section, so Frappe shows the tab; the Visits section goes inside it.
			const $home = tabSection(visits, "reckon-crm-visits-home");
			frm.$wrapper.find('[id^="reckon-crm-visits-"]').appendTo($home);
		}
		const details = layout.tabs.find((t) => t !== visits && t.df && t.df.label === "Details");
		const rest = layout.tabs.filter((t) => t !== visits && t !== details);
		const ordered = [details, ...rest, visits].filter(Boolean);
		for (const t of ordered) { t.tab_link.appendTo(t.tab_link.parent()); t.wrapper.appendTo(t.wrapper.parent()); }
		layout.tabs = ordered;
		// One page to enter and update: the "Person" and "Others" tabs are shown in order under Details, each under a
		// small heading, and their own tabs are hidden. A jump to one of them (a missing mandatory field, say) opens
		// Details instead, since that is where their fields now are.
		let mergedWasActive = false;
		if (details) {
			for (const tab of layout.tabs.filter((t) => t.df && MERGED_TABS.includes(t.df.label))) {
				mergedWasActive = mergedWasActive || tab.is_active();
				$(`<div class="reckon-crm-merged-head">${esc(__(tab.df.label))}</div>`).appendTo(details.wrapper);
				tab.wrapper.children().appendTo(details.wrapper);
				tab.df.hidden = 1;
				tab.tab_link.addClass("hide");
				tab.wrapper.addClass("hide");
				tab.set_active = () => details.set_active();
			}
			if (frm.doctype === "CRM Lead") leadSimpleForm(frm, details);
		}
		if (visitsWasActive || mergedWasActive || !layout.tabs.some((t) => t.is_active())) {
			const first = layout.tabs.find((t) => t !== visits && !t.df.hidden);
			if (first) first.set_active();
		}
	}

	// ---- Activity tabs on Lead and Deal: Tasks, Notes, Call Logs (just before Visits) ----
	// Real Frappe tabs (layout.make_tab), so switching, the URL hash and hiding work as for the doctype's own tabs.
	// Each lists the records that point at this lead or deal (reference_doctype / reference_docname), read with the
	// person's own permissions, and has one add button. A new record lands in the same company through the normal
	// scoping hooks.
	const ACTIVITIES = [
		{ key: "tasks", label: "Tasks", doctype: "CRM Task", add: "New task",
			fields: ["name", "title", "status", "priority", "due_date", "assigned_to"] },
		{ key: "notes", label: "Notes", doctype: "FCRM Note", add: "Add note",
			fields: ["name", "title", "content", "owner", "creation"] },
		{ key: "calls", label: "Call Logs", doctype: "CRM Call Log", add: "Log a call",
			fields: ["name", "type", "status", "duration", "start_time", "creation", "caller", "receiver", "from", "to"] },
	];
	const ACTIVITY_DOCTYPES = ["CRM Lead", "CRM Deal"];

	function durationText(seconds) {
		const s = Math.round(Number(seconds) || 0);
		if (!s) return "";
		const m = Math.floor(s / 60);
		return m ? `${m} min${s % 60 ? ` ${s % 60} s` : ""}` : `${s} s`;
	}

	function activityTabs(frm) {
		const layout = frm.layout;
		if (!ACTIVITY_DOCTYPES.includes(frm.doctype) || !layout || !layout.make_tab) return;
		if (!layout.__reckonActivity) {
			layout.__reckonActivity = {};
			const visits = visitsTab(layout);
			const { section, current_tab } = layout;
			for (const a of ACTIVITIES) {
				const tab = layout.make_tab({ fieldtype: "Tab Break", fieldname: `reckon_${a.key}`, label: __(a.label) });
				const $box = tabSection(tab, "reckon-crm-activity").html(`<div class="reckon-crm-activity-head">
					<span class="text-muted"></span>
					<button class="btn btn-xs btn-primary">${esc(__(a.add))}</button></div>
					<div class="reckon-crm-activity-list"></div>`);
				$box.find("button").on("click", () => addActivity(frm, a));
				layout.__reckonActivity[a.key] = { tab, $box };
			}
			layout.section = section;
			layout.current_tab = current_tab;
			// Order: Details, Tasks, Notes, Call Logs, Visits, then the doctype's other tabs (Products, SLA, Log,
			// Syncing) at the end. The tab bar, the panes and layout.tabs all follow it.
			const activity = ACTIVITIES.map((a) => layout.__reckonActivity[a.key].tab);
			const first = layout.tabs.find((t) => t.df && t.df.label === "Details" && t !== visits);
			const front = [first, ...activity, visits].filter(Boolean);
			const ordered = [...front, ...layout.tabs.filter((t) => !front.includes(t))];
			for (const t of ordered) { t.tab_link.appendTo(t.tab_link.parent()); t.wrapper.appendTo(t.wrapper.parent()); }
			layout.tabs = ordered;
		}
		const made = layout.tabs.find((t) => t.df && t.df.fieldname === "reckon_visits");
		if (made) { made.df.hidden = frm.doc.__islocal ? 1 : 0; made.refresh(); }
		for (const a of ACTIVITIES) {
			const { tab } = layout.__reckonActivity[a.key];
			tab.df.hidden = frm.doc.__islocal ? 1 : 0;
			tab.refresh();
			if (!frm.doc.__islocal) loadActivity(frm, a);
		}
		// A new record hides these tabs: when one of them was open, go to the first tab instead of an empty page.
		const open = layout.tabs.find((t) => t.is_active());
		if (open && open.hidden) {
			const first = layout.tabs.find((t) => !t.hidden);
			if (first) first.set_active();
		}
	}

	function activityRow(a, r) {
		const open = (label) => `<a href="/desk/${frappe.router.slug(a.doctype)}/${encodeURIComponent(r.name)}">${esc(label || r.name)}</a>`;
		const when = (v) => (v ? esc(frappe.datetime.str_to_user(v)) : "");
		if (a.key === "tasks") {
			return `<div class="reckon-crm-activity-row"><span class="indicator-pill ${r.status === "Done" ? "green" : r.status === "Canceled" ? "gray" : "blue"}">${esc(__(r.status || "Todo"))}</span>
				<b>${open(r.title)}</b><span class="text-muted">${r.due_date ? `${esc(__("Due"))} ${when(r.due_date)}` : ""}</span>
				<span class="text-muted">${esc(__(r.priority || ""))}</span><span class="text-muted">${esc(r.assigned_to || "")}</span></div>`;
		}
		if (a.key === "notes") {
			const text = $("<div>").html(r.content || "").text().trim();
			return `<div class="reckon-crm-activity-row reckon-crm-activity-note"><b>${open(r.title)}</b>
				<span class="text-muted">${esc(r.owner)} · ${when(r.creation)}</span><p>${esc(text.slice(0, 300))}${text.length > 300 ? "…" : ""}</p></div>`;
		}
		return `<div class="reckon-crm-activity-row"><span class="indicator-pill ${r.status === "Completed" ? "green" : "orange"}">${esc(__(r.status || ""))}</span>
			<b>${open(`${__(r.type || "Call")} · ${r.type === "Incoming" ? r.from || "" : r.to || ""}`)}</b>
			<span class="text-muted">${when(r.start_time || r.creation)}</span><span class="text-muted">${esc(durationText(r.duration))}</span>
			<span class="text-muted">${esc(r.caller || r.receiver || "")}</span></div>`;
	}

	async function loadActivity(frm, a) {
		const { tab, $box } = frm.layout.__reckonActivity[a.key];
		const docname = frm.doc.name;
		let rows = [];
		try {
			rows = await frappe.db.get_list(a.doctype, { fields: a.fields, order_by: "creation desc", limit: 50,
				filters: { reference_doctype: frm.doctype, reference_docname: docname } });
		} catch (e) {
			rows = [];
		}
		if (frm.doc.name !== docname) return; // another record was opened meanwhile
		tab.tab_link.find(".nav-link").text(rows.length ? `${__(a.label)} (${rows.length})` : __(a.label));
		$box.find(".reckon-crm-activity-head .text-muted").text(rows.length ? "" : __("Nothing yet."));
		$box.find(".reckon-crm-activity-list").html(rows.map((r) => activityRow(a, r)).join(""));
	}

	function activityPhone(frm) {
		return frm.doc.mobile_no || frm.doc.phone || "";
	}

	function addActivity(frm, a) {
		const ref = { reference_doctype: frm.doctype, reference_docname: frm.doc.name };
		const done = (message) => { frappe.show_alert({ message, indicator: "green" }); loadActivity(frm, a); };
		const fail = (e) => frappe.msgprint((e && e.message) || __("Could not save."));
		if (a.key === "tasks") {
			const d = new frappe.ui.Dialog({ title: __("New task"), fields: [
				{ fieldname: "title", fieldtype: "Data", label: __("Title"), reqd: 1 },
				{ fieldname: "due_date", fieldtype: "Datetime", label: __("Due") },
				{ fieldname: "assigned_to", fieldtype: "Link", options: "User", label: __("Assigned to"), default: frappe.session.user },
				{ fieldname: "col", fieldtype: "Column Break" },
				{ fieldname: "status", fieldtype: "Select", label: __("Status"), options: "Backlog\nTodo\nIn Progress\nDone\nCanceled", default: "Todo" },
				{ fieldname: "priority", fieldtype: "Select", label: __("Priority"), options: "Low\nMedium\nHigh", default: "Medium" },
				{ fieldname: "sec", fieldtype: "Section Break" },
				{ fieldname: "description", fieldtype: "Text Editor", label: __("Description") },
			], primary_action_label: __("Save"), primary_action: (v) => {
				frappe.db.insert({ doctype: "CRM Task", ...ref, ...v }).then(() => { d.hide(); done(__("Task added")); }, fail);
			} });
			return d.show();
		}
		if (a.key === "notes") {
			const d = new frappe.ui.Dialog({ title: __("Add note"), fields: [
				{ fieldname: "title", fieldtype: "Data", label: __("Title"), reqd: 1 },
				{ fieldname: "content", fieldtype: "Text Editor", label: __("Note") },
			], primary_action_label: __("Save"), primary_action: (v) => {
				frappe.db.insert({ doctype: "FCRM Note", ...ref, ...v }).then(() => { d.hide(); done(__("Note added")); }, fail);
			} });
			return d.show();
		}
		const d = new frappe.ui.Dialog({ title: __("Log a call"), fields: [
			{ fieldname: "type", fieldtype: "Select", label: __("Call"), options: "Outgoing\nIncoming", default: "Outgoing", reqd: 1 },
			{ fieldname: "phone", fieldtype: "Data", label: __("Their number"), default: activityPhone(frm), reqd: 1 },
			{ fieldname: "my_phone", fieldtype: "Data", label: __("Your number"), reqd: 1,
				description: __("Both ends of a call are kept as phone numbers.") },
			{ fieldname: "status", fieldtype: "Select", label: __("Result"), reqd: 1, default: "Completed",
				options: "Completed\nNo Answer\nBusy\nFailed\nCanceled" },
			{ fieldname: "col", fieldtype: "Column Break" },
			{ fieldname: "start_time", fieldtype: "Datetime", label: __("When"), default: frappe.datetime.now_datetime() },
			{ fieldname: "minutes", fieldtype: "Float", label: __("Duration (minutes)") },
			{ fieldname: "sec", fieldtype: "Section Break" },
			{ fieldname: "note", fieldtype: "Small Text", label: __("What was said (saved as a note)") },
		], primary_action_label: __("Save"), primary_action: async (v) => {
			const me = frappe.session.user;
			const outgoing = v.type === "Outgoing";
			try {
				// The call first, then its note, so a refused call leaves no stray note behind.
				const id = `CALL-${frappe.datetime.now_datetime().replace(/\D/g, "")}-${Math.random().toString(36).slice(2, 7)}`;
				const call = await frappe.db.insert({ doctype: "CRM Call Log", id, ...ref, telephony_medium: "Manual",
					medium: "Manual", type: v.type, status: v.status, start_time: v.start_time,
					duration: Math.round((v.minutes || 0) * 60), from: outgoing ? v.my_phone : v.phone,
					to: outgoing ? v.phone : v.my_phone, caller: outgoing ? me : null, receiver: outgoing ? null : me });
				let note;
				if ((v.note || "").trim()) {
					note = (await frappe.db.insert({ doctype: "FCRM Note", ...ref, title: __("Call: {0}", [v.phone]),
						content: frappe.utils.escape_html(v.note).replace(/\n/g, "<br>") })).name;
					await frappe.db.set_value("CRM Call Log", call.name, "note", note);
				}
				d.hide();
				done(__("Call logged"));
				if (note) loadActivity(frm, ACTIVITIES.find((x) => x.key === "notes"));
			} catch (e) {
				fail(e);
			}
		} });
		d.show();
		frappe.db.get_value("User", frappe.session.user, ["mobile_no", "phone"]).then((r) => {
			const mine = r && r.message && (r.message.mobile_no || r.message.phone);
			if (mine && !d.get_value("my_phone")) d.set_value("my_phone", mine);
		});
	}

	function refreshReferenceForm(frm) {
		leadCompanyFields(frm);
		arrangeReferenceTabs(frm);
		activityTabs(frm);
		if (frm.doc.__islocal) return;
		const group = __("Field Visits");
		const ref = { doctype: frm.doctype, name: frm.doc.name };
		frm.add_custom_button(__("Schedule visit"), () => scheduleVisit(ref), group);
		frm.add_custom_button(__("View visits"), () => frappe.set_route("List", "CRM Field Visit",
			{ reference_doctype: frm.doctype, reference_name: frm.doc.name }), group);
		frm.add_custom_button(__("Add customer location"), () => frappe.new_doc("CRM Customer Location",
			{ reference_doctype: frm.doctype, reference_name: frm.doc.name, location_name: frm.doc.organization || frm.doc.organization_name || frm.doc.name }), group);
		renderVisitsSection(frm);
		if (["CRM Lead", "CRM Deal"].includes(frm.doctype)) {
			frm.add_custom_button(__("Copilot"), () => showCopilot(frm), __("Sales Agent"));
		}
	}

	async function renderVisitsSection(frm) {
		const $panel = formPanel(frm, "visits");
		let rows = [];
		try {
			rows = await call("visits.list_visits", { reference_doctype: frm.doctype, reference_name: frm.doc.name }, "GET") || [];
		} catch (e) { $panel.empty(); return; }
		const user = frappe.session.user;
		// What happened at a completed visit, under its line.
		const report = (v) => {
			if (v.status !== "Completed") return "";
			const lines = [v.outcome && `<b>${esc(v.outcome)}</b>`, v.meeting_summary && `<p>${esc(v.meeting_summary)}</p>`,
				(v.products || []).length && productChips(v.products),
				v.next_followup_date && `<small>${esc(__("Next follow-up"))}: ${esc(frappe.datetime.str_to_user(v.next_followup_date))}</small>`].filter(Boolean);
			return lines.length ? `<div class="reckon-crm-visit-report">${lines.join("")}</div>` : "";
		};
		const item = (v) => {
			const action = v.assigned_to === user && v.status === "Planned" ? __("Check in")
				: v.assigned_to === user && v.status === "Started" ? __("Check out") : __("Open");
			return `<a class="reckon-crm-visit" href="${esc(`${DESK}/crm-field-visit/${encodeURIComponent(v.name)}`)}" data-name="${esc(v.name)}">
				<span class="indicator-pill ${statusColour(v.status)}">${esc(__(v.status))}</span>
				<span class="reckon-crm-visit-when">${esc(frappe.datetime.str_to_user(v.planned_date))}${v.planned_start_time ? " " + esc(String(v.planned_start_time).slice(0, 5)) : ""}</span>
				<span class="reckon-crm-visit-what">${esc(v.visit_purpose || "")}</span>
				<span class="reckon-crm-visit-who">${esc(v.assigned_to)}</span>
				<span class="reckon-crm-visit-go">${esc(action)} →</span></a>${report(v)}`;
		};
		$panel.html(`<div class="reckon-crm-card">
			<div class="reckon-crm-head"><b>${esc(__("Field Visits"))}</b>
				<button class="btn btn-xs btn-default reckon-crm-schedule">${esc(__("Schedule visit"))}</button></div>
			${rows.length ? `<div class="reckon-crm-visits">${rows.slice(0, 5).map(item).join("")}</div>
				${rows.length > 5 ? `<a class="small reckon-crm-all" href="#">${esc(__("All {0} visits", [rows.length]))}</a>` : ""}`
				: `<p class="reckon-crm-note">${esc(__("No visits yet."))}</p>`}
		</div>`);
		$panel.find(".reckon-crm-schedule").on("click", () => scheduleVisit({ doctype: frm.doctype, name: frm.doc.name }));
		$panel.find(".reckon-crm-all").on("click", (e) => { e.preventDefault(); frappe.set_route("List", "CRM Field Visit",
			{ reference_doctype: frm.doctype, reference_name: frm.doc.name }); });
		$panel.find(".reckon-crm-visit").on("click", (e) => { e.preventDefault(); frappe.set_route("Form", "CRM Field Visit", $(e.currentTarget).data("name")); });
	}

	async function showCopilot(frm) {
		let data;
		try {
			const r = await frappe.call({ method: API + "copilot.summary", args: { doctype: frm.doctype, docname: frm.doc.name }, freeze: true });
			data = r.message.data;
		} catch (e) { return; }
		const body = !data.linked ? `<p>${esc(data.reason || __("No Sales Agent record for this lead yet."))}</p>`
			: `<p>${esc(data.summary)}</p><p><b>${esc(__("Next step"))}:</b> ${esc(data.next_step)}</p>
				${(data.risks || []).length ? `<p><b>${esc(__("Watch out"))}</b></p><ul>${data.risks.map((r) => `<li>${esc(r)}</li>`).join("")}</ul>` : ""}`;
		frappe.msgprint({ title: __("Copilot"), message: body, wide: true });
	}

	root.reckon_crm = Object.assign(root.reckon_crm || {}, pure, {
		call, context, currentPosition, drawMap, scheduleVisit,
		setupVisitForm, refreshVisitForm, refreshLocationForm, refreshReferenceForm,
	});
})(typeof window !== "undefined" ? window : globalThis);
