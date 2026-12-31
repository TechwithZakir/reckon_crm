"""Record when reminders go live, so tasks and visits that were already late are never reminded or marked Missed."""

from reckon_crm.services.reminders import ensure_started


def execute():
    ensure_started()
