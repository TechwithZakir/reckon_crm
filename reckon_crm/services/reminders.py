"""Due and overdue reminders for CRM Tasks and planned visits, and the daily Missed job. Scheduler only.

When a person is reminded (site time):

* task, all day: 08:00 on the day. Task with a time: one hour before (17:00 at the latest).
* task still open: 08:00 on the next day.
* visit without a time: 08:00 on the day, and 17:00 if nobody checked in. Visit with a time: one hour before, and at the
  planned end (or an hour after the start). The next day the visit is marked Missed, with no third message.

Each reminder is a bell entry (Reckon Aura also sends those to phones) and one email per person per run. CRM Reminder
Log holds one uniquely named row per reminder, so nothing is sent twice; a new due date is a new reminder. Nothing that
was due before ``reminders_from`` (the first run after go-live) is ever reminded or marked Missed.
"""

import hashlib
from datetime import datetime, time, timedelta

import frappe
from frappe.utils import cint, escape_html, get_datetime, get_time, get_url_to_form, getdate, now_datetime

from reckon_crm.services.settings import DEFAULTS, get_settings

SETTINGS = "Reckon CRM Settings"
LOG = "CRM Reminder Log"
MORNING = time(8, 0)
EVENING = time(17, 0)
HOUR = timedelta(hours=1)
LATE_DAYS = 7  # after a scheduler outage, older reminders are dropped instead of sent in one burst
KEEP_LOG_DAYS = 180
CLOSED_TASKS = ("Done", "Canceled")


# ---- Pure rules (unit-tested without a site) ----

def task_moments(due_date, all_day=False):
    """(due day, when to remind, when it counts as overdue)"""
    due = get_datetime(due_date)
    day = due.date()
    if all_day or due.time() == time.min:
        remind = datetime.combine(day, MORNING)
    else:
        remind = min(due - HOUR, datetime.combine(day, EVENING))
    return day, remind, datetime.combine(day + timedelta(days=1), MORNING)


def visit_moments(planned_date, start=None, end=None):
    day = getdate(planned_date)
    if not start:
        return day, datetime.combine(day, MORNING), datetime.combine(day, EVENING)
    begins = datetime.combine(day, get_time(start))
    ends = datetime.combine(day, get_time(end)) if end else begins + HOUR
    return day, begins - HOUR, min(ends, datetime.combine(day, time(23, 0)))


def reminder_kind(now, day, remind, overdue, started):
    """"Due", "Overdue" or None for an item that is still open."""
    if now >= overdue:
        fresh = overdue >= started and day >= started.date() and now - overdue <= timedelta(days=LATE_DAYS)
        return "Overdue" if fresh else None
    if now >= remind and remind >= started:
        return "Due"
    return None


def reminder_key(doctype, name, kind, moment, user):
    return hashlib.sha1("|".join(map(str, (doctype, name, kind, moment, user))).encode()).hexdigest()


def is_all_day(row):
    return bool(cint(row.get("all_day"))) or get_datetime(row.due_date).time() == time.min


# ---- Site ----

def ensure_started():
    """The go-live moment, stored once. Also writes the switches a site never saved, so the form shows what applies."""
    saved = frappe.db.get_singles_dict(SETTINGS) or {}
    for field, value in DEFAULTS.items():
        if saved.get(field) is None:
            frappe.db.set_single_value(SETTINGS, field, value)
    started = saved.get("reminders_from")
    if not started:
        started = now_datetime()
        frappe.db.set_single_value(SETTINGS, "reminders_from", started)
    return get_datetime(started)


def open_tasks(now):
    fields = ["name", "title", "due_date", "assigned_to", "owner"]
    if frappe.get_meta("CRM Task").has_field("all_day"):
        fields.append("all_day")
    rows = frappe.get_all("CRM Task", fields=fields, order_by="due_date asc", filters=[
        ["status", "not in", CLOSED_TASKS], ["due_date", "is", "set"],
        ["due_date", ">=", now - timedelta(days=LATE_DAYS + 2)], ["due_date", "<=", now + timedelta(days=1)]])
    # A task that only mirrors a visit is covered by the visit's own reminder.
    mirrors = set(frappe.get_all("CRM Field Visit", filters={"crm_task": ["in", [str(r.name) for r in rows]]},
                                 pluck="crm_task")) if rows else set()
    return [r for r in rows if str(r.name) not in {str(m) for m in mirrors}]


def open_visits(now):
    return frappe.get_all("CRM Field Visit", order_by="planned_date asc", filters=[
        ["status", "=", "Planned"], ["planned_date", ">=", (now - timedelta(days=1)).date()],
        ["planned_date", "<=", (now + timedelta(days=1)).date()]],
        fields=["name", "reference_doctype", "reference_name", "planned_date", "planned_start_time", "planned_end_time",
                "assigned_to"])


def task_text(row, kind):
    title = row.title or str(row.name)
    if kind == "Overdue":
        return f"Overdue task: {title}"
    due = get_datetime(row.due_date)
    return f"Task due today: {title}" if is_all_day(row) else f"Task due at {due:%H:%M}: {title}"


def visit_text(row, kind):
    field = frappe.get_meta(row.reference_doctype).title_field
    title = (field and frappe.db.get_value(row.reference_doctype, row.reference_name, field)) or row.reference_name
    if kind == "Overdue":
        return f"No check-in yet for today's visit: {title}"
    at = f" at {get_time(row.planned_start_time):%H:%M}" if row.planned_start_time else ""
    return f"Visit today{at}: {title}"


def collect(now, started):
    """Reminders due now, grouped by person: {user: [reminder, ...]}. Reads only."""
    found = []
    for row in open_tasks(now):
        day, remind, overdue = task_moments(row.due_date, is_all_day(row))
        kind = reminder_kind(now, day, remind, overdue, started)
        if kind:
            found.append(("CRM Task", row, kind, get_datetime(row.due_date), row.assigned_to or row.owner, task_text))
    for row in open_visits(now):
        day, remind, overdue = visit_moments(row.planned_date, row.planned_start_time, row.planned_end_time)
        kind = reminder_kind(now, day, remind, overdue, started)
        if kind and day == now.date():
            found.append(("CRM Field Visit", row, kind, overdue, row.assigned_to, visit_text))
    people = {}
    for doctype, row, kind, moment, user, text in found:
        key = reminder_key(doctype, row.name, kind, moment, user)
        if not user or frappe.db.exists(LOG, key):
            continue
        people.setdefault(user, []).append(frappe._dict(key=key, doctype=doctype, name=str(row.name), kind=kind,
                                                        due_on=moment, text=text(row, kind)))
    return people


def can_be_told(user, item):
    return bool(frappe.has_permission(item.doctype, "read", item.name, user=user))


def send_bell(user, item):
    """The log row first: its unique name is what stops a second reminder."""
    frappe.get_doc({"doctype": LOG, "reminder_key": item.key, "reference_doctype": item.doctype,
                    "reference_name": item.name, "kind": item.kind, "due_on": item.due_on, "user": user,
                    }).insert(ignore_permissions=True)
    # "Alert" is never emailed by Frappe itself; send_email below sends one message for all of them.
    frappe.get_doc({"doctype": "Notification Log", "type": "Alert", "for_user": user, "from_user": user,
                    "subject": escape_html(item.text), "document_type": item.doctype, "document_name": item.name,
                    }).insert(ignore_permissions=True)


def send_email(user, items):
    from frappe.desk.doctype.notification_settings.notification_settings import is_email_notifications_enabled

    address = frappe.db.get_value("User", user, "email")
    if not items or not address or not is_email_notifications_enabled(user):
        return
    lines = "".join(f'<li><a href="{escape_html(get_url_to_form(i.doctype, i.name))}">{escape_html(i.text)}</a></li>'
                    for i in items)
    subject = items[0].text if len(items) == 1 else f"{len(items)} CRM follow-ups need you"
    frappe.sendmail(recipients=[address], subject=subject[:140], message=f"<p>Reckon CRM reminder:</p><ul>{lines}</ul>")


def remind_person(user, items):
    from frappe.desk.doctype.notification_settings.notification_settings import is_notifications_enabled

    if user == "Guest" or not frappe.db.get_value("User", user, "enabled") or not is_notifications_enabled(user):
        return []
    sent = []
    for item in items:
        if not can_be_told(user, item):
            continue
        frappe.db.savepoint("reckon_reminder")
        try:
            send_bell(user, item)
            sent.append(item)
        except Exception:
            frappe.db.rollback(save_point="reckon_reminder")
            frappe.log_error(title=f"CRM reminder not sent: {item.doctype} {item.name}")
    frappe.db.savepoint("reckon_reminder_email")
    try:
        send_email(user, sent)
    except Exception:
        # No outgoing email on the site, say. The bell entries stand.
        frappe.db.rollback(save_point="reckon_reminder_email")
        frappe.log_error(title="CRM reminder email not sent")
    return sent


def send_reminders():
    """Every 15 minutes."""
    started = ensure_started()
    frappe.db.commit()
    if not get_settings()["send_reminders"]:
        return
    for user, items in collect(now_datetime(), started).items():
        remind_person(user, items)
        frappe.db.commit()


def mark_missed_visits():
    """Daily: a visit planned for a day that has passed, with no check-in, is Missed."""
    from reckon_crm.services.visit_service import mark_missed

    started = ensure_started()
    today = now_datetime().date()
    for name in frappe.get_all("CRM Field Visit", pluck="name", filters=[
            ["status", "=", "Planned"], ["planned_date", "is", "set"], ["planned_date", "<", today],
            ["planned_date", ">=", started.date()]]):
        frappe.db.savepoint("reckon_missed")
        try:
            mark_missed(name)
        except Exception:
            frappe.db.rollback(save_point="reckon_missed")
            frappe.log_error(title=f"CRM visit not marked Missed: {name}")
    frappe.db.delete(LOG, {"creation": ["<", now_datetime() - timedelta(days=KEEP_LOG_DAYS)]})
