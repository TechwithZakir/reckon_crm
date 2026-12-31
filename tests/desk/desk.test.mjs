// Pure helpers of reckon_crm/public/js/reckon_crm_desk.js, and that the Desk scripts wire up as expected.
import { test } from 'node:test'
import assert from 'node:assert/strict'
import fs from 'node:fs'
import vm from 'node:vm'
import { createRequire } from 'node:module'

const require = createRequire(import.meta.url)
const root = new URL('../../reckon_crm/', import.meta.url)
const desk = require('../../reckon_crm/public/js/reckon_crm_desk.js')
const read = (path) => fs.readFileSync(new URL(path, root), 'utf8')

test('coordinates are checked before anything is drawn', () => {
  assert.deepEqual(desk.validCoordinates('23.8', '90.4'), { lat: 23.8, lon: 90.4 })
  for (const [lat, lon] of [['', '90'], [null, 1], [91, 0], [0, 181], ['x', 1], [undefined, undefined], [0, 0]]) {
    assert.equal(desk.validCoordinates(lat, lon), null)
  }
  assert.match(desk.osmLink(23.8, 90.4), /^https:\/\/www\.openstreetmap\.org\/\?mlat=23\.8&mlon=90\.4/)
  assert.equal(desk.osmLink('', ''), null)
})

test('only the assigned person checks in and out, and only in the right status', () => {
  const visit = { name: 'v1', assigned_to: 'rep@x.com', status: 'Planned' }
  assert.deepEqual(desk.visitActions(visit, 'rep@x.com', {}), ['check_in', 'check_distance', 'cancel'])
  assert.deepEqual(desk.visitActions(visit, 'boss@x.com', {}), ['cancel'])
  assert.deepEqual(desk.visitActions({ ...visit, status: 'Started' }, 'rep@x.com', {}), ['check_out', 'check_distance'])
  for (const status of ['Completed', 'Cancelled', 'Missed']) {
    assert.deepEqual(desk.visitActions({ ...visit, status }, 'rep@x.com', { sync_calendar: 1 }), [], status)
  }
  assert.deepEqual(desk.visitActions({ ...visit, __islocal: 1 }, 'rep@x.com', {}), [])
  assert.ok(desk.visitActions(visit, 'rep@x.com', { sync_calendar: 1 }).includes('sync_calendar'))
  assert.ok(!desk.visitActions({ ...visit, calendar_event: 'EV1' }, 'rep@x.com', { sync_calendar: 1 }).includes('sync_calendar'))
})

test('location errors tell the person what to do', () => {
  assert.match(desk.geoErrorMessage(1), /blocked/)
  assert.match(desk.geoErrorMessage(3), /timed out/)
  assert.match(desk.geoErrorMessage(2), /not available/)
})

test('distance is shown only when it was verified against a location', () => {
  assert.equal(desk.distanceText({}), 'Not checked in')
  assert.equal(desk.distanceText({ checkin_time: 't', geo_status: 'Within Radius' }), 'Not verified')
  assert.equal(desk.distanceText({ checkin_time: 't', customer_location: 'L', geo_status: 'Location Unavailable' }), 'Not verified')
  assert.equal(desk.distanceText({ checkin_time: 't', customer_location: 'L', geo_status: 'Outside Radius', distance_from_customer: 151.6 }), '152 m')
})

test('map points: customer with radius, then check-in and check-out', () => {
  const visit = { checkin_time: 'a', checkin_latitude: 23.81, checkin_longitude: 90.41,
    checkout_time: 'b', checkout_latitude: 23.82, checkout_longitude: 90.42,
    customer_location: 'L1', location_latitude: 23.8, location_longitude: 90.4, allowed_radius: 100 }
  const points = desk.visitPoints(visit)
  assert.deepEqual(points.map((p) => p.kind), ['customer', 'checkin', 'checkout'])
  assert.equal(points[0].radius, 100)
  const planned = desk.visitPoints({}, { latitude: 1, longitude: 2, geofence_radius: 50, location_name: 'Shop' })
  assert.deepEqual(planned, [{ kind: 'customer', label: 'Shop', lat: 1, lon: 2, radius: 50 }])
  assert.deepEqual(desk.visitPoints({ checkin_time: 'a', checkin_latitude: null, checkin_longitude: null }), [])
  // No customer location on the visit: its empty location fields (0, 0) are not drawn.
  assert.deepEqual(desk.visitPoints({ location_latitude: 0, location_longitude: 0, allowed_radius: 0 }).length, 0)
})

test('the schedule dialog sends only the fields the server accepts', () => {
  const data = desk.schedulePayload({ visit_type: 'Demo', visit_purpose: '  Show the app ', planned_date: '2026-12-24',
    planned_start_time: '10:00:00', customer_location: '', assigned_users: ['a'], extra: 'x' }, { doctype: 'CRM Lead', name: 'L-1' })
  assert.deepEqual(data, { reference_doctype: 'CRM Lead', reference_name: 'L-1', visit_type: 'Demo',
    visit_purpose: 'Show the app', planned_date: '2026-12-24', planned_start_time: '10:00:00' })
  assert.deepEqual(desk.scheduleUsers({ assigned_users: ['a', 'b', 'a'] }, 'me', true), ['a', 'b'])
  assert.deepEqual(desk.scheduleUsers({ assigned_users: ['a'] }, 'me', false), ['me'])
  assert.deepEqual(desk.scheduleUsers({}, 'me', true), ['me'])
  assert.equal(desk.todayISO(new Date(2026, 0, 5)), '2026-01-05')
})

test('the Desk scripts register on the right forms and views', () => {
  const handlers = {}
  const frappe = { ui: { form: { on: (doctype, events) => { handlers[doctype] = events } } },
    listview_settings: {}, views: { calendar: {} } }
  const context = vm.createContext({ frappe, __: (s) => s, window: {} })
  vm.runInContext(read('public/js/crm_reference_visits.js'), context)
  vm.runInContext(read('reckon_crm/doctype/crm_field_visit/crm_field_visit.js'), context)
  vm.runInContext(read('reckon_crm/doctype/crm_customer_location/crm_customer_location.js'), context)
  vm.runInContext(read('reckon_crm/doctype/crm_field_visit/crm_field_visit_list.js'), context)
  vm.runInContext(read('reckon_crm/doctype/crm_field_visit/crm_field_visit_calendar.js'), context)
  assert.deepEqual(Object.keys(handlers).sort(), ['CRM Customer Location', 'CRM Deal', 'CRM Field Visit', 'CRM Lead', 'CRM Organization'])
  assert.equal(typeof handlers['CRM Field Visit'].refresh, 'function')
  assert.equal(typeof frappe.listview_settings['CRM Field Visit'].get_indicator, 'function')
  const calendar = frappe.views.calendar['CRM Field Visit']
  assert.equal(calendar.field_map.start, 'planned_date')
  assert.ok(!('allDay' in calendar.field_map), 'no all_day column exists on the DocType')
})

test('check-in and check-out go through the server APIs, never a form save', () => {
  const source = read('public/js/reckon_crm_desk.js')
  for (const method of ['"visits.check_in"', '"visits.check_out"', '"visits.cancel"', '"geo.preview"', '"visits.schedule_many"']) {
    assert.ok(source.includes(method), method)
  }
  assert.ok(!/frm\.save\(/.test(source))
  assert.ok(!/watchPosition/.test(source), 'no continuous GPS tracking')
})

test('check-out sends the report, and a follow-up type only with a date', () => {
  const products = [{ product_type: 'Item', product: 'SKU-1', product_name: 'Soap', interest_level: 'High', notes: ' 50 ' }]
  assert.deepEqual(desk.checkOutPayload({ outcome: ' Won ', meeting_summary: ' Met owner ', followup_type: 'Planned visit' }, products),
    { outcome: 'Won', meeting_summary: 'Met owner', notes: '', next_followup_date: '',
      products: [{ product_type: 'Item', product: 'SKU-1', interest_level: 'High', notes: '50' }] })
  assert.equal(desk.checkOutPayload({ next_followup_date: '2027-01-05', followup_type: 'Planned visit' }).followup_type, 'CRM Field Visit')
  assert.equal(desk.checkOutPayload({ next_followup_date: '2027-01-05' }).followup_type, 'CRM Task')
})

test('a product is added once, with a medium interest to start', () => {
  const one = desk.addProduct([], { product_type: 'Item', product: 'A', product_name: 'A' })
  assert.equal(one[0].interest_level, 'Medium')
  assert.equal(desk.addProduct(one, { product_type: 'Item', product: 'A' }).length, 1)
  assert.equal(desk.addProduct(one, { product_type: 'CRM Product', product: 'A' }).length, 2)
})

test('the dashboard and the map ask the server for their figures', () => {
  const dash = read('reckon_crm/page/reckon_crm_dashboard/reckon_crm_dashboard.js')
  assert.match(dash, /dashboard_details/)
  assert.match(read('reckon_crm/page/reckon_crm_visit_map/reckon_crm_visit_map.js'), /visit_map\.day_checkins/)
})
