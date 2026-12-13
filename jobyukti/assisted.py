"""A user-operated browser. Only the user can send the application."""
from threading import Thread
from urllib.parse import urlsplit
from uuid import uuid4

from playwright.sync_api import Error

from jobyukti.application_forms import HostedForm, SUCCESS, browser_page, target
from jobyukti.application_queue import LIMIT, editable, reserve_attempt, snapshot, today, used_today
from jobyukti.profile.store import read_profile
from jobyukti.ui.tracker import key, records, update_records


def decision(directory, jobs, uid, version, status, reason, **details):
    def change(rows):
        row = rows[uid]
        if row.get("version") != version:
            raise ValueError("This application changed. Refresh to see its current status.")
        if not details.get("proof"):
            editable(row)
        if status == "Applied manually":
            row.update(applied=row.get("applied") or today(), ever_applied=True)
        row.update(status=status, reason=reason, updated_day=today(), version=uuid4().hex, **details)
    update_records(directory, jobs, change)


def launch(directory, jobs, job, version):
    target(job)
    uid = key(job)
    token = uuid4().hex
    rows = records(directory, jobs)
    editable(rows[uid])
    if rows[uid].get("version") != version or used_today(rows) >= LIMIT:
        raise ValueError("Review changed or daily limit reached.")

    def before_send():
        update_records(directory, jobs, lambda rows: reserve_attempt(rows, uid, version, token))

    def watch():
        try:
            with browser_page(visible=True) as page:
                form = HostedForm(page, job)
                try:
                    form.prepare(read_profile(directory)[0], assisted=True)
                except (ValueError, Error):
                    pass  # Leave the live page available for the user.
                receipt = page.get_by_text(SUCCESS).first
                already_visible = receipt.is_visible()
                form.before_send = before_send
                form.manual = True
                while not page.is_closed():
                    page.wait_for_timeout(500)
                    if (form.accepted and not already_visible and receipt.is_visible()
                            and urlsplit(page.url).hostname == urlsplit(form.url).hostname):
                        decision(directory, jobs, uid, token, "Applied manually", "Employer receipt after manual submission.",
                                 proof=snapshot(page, directory))
                        return
        except (ValueError, OSError, Error):
            # Closing before sending leaves the existing review available. After
            # sending, a missing receipt leaves the durable confirmation question.
            return
    Thread(target=watch, daemon=True).start()
