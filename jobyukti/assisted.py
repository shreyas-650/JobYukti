"""A user-operated browser. Only the user can send the application."""
from threading import Thread
from urllib.parse import urlsplit
from uuid import uuid4

from playwright.sync_api import Error

from jobyukti import assistance_state as sessions
from jobyukti.application_forms import (FORMS, HostedForm, SUCCESS, browser_page, check_identity,
                                        gate, inspect_form, target)
from jobyukti.matching.form_answers import sensitive_question
from jobyukti.application_queue import LIMIT, editable, fresh_job, reserve_attempt, scoped_letter, snapshot, today, used_today
from jobyukti.profile.store import read_profile
from jobyukti.ui.tracker import key, records, update_records, user_decision


def decision(directory, jobs, uid, version, status, reason, **details):
    def change(rows):
        row = rows[uid]
        if row.get("version") != version:
            raise ValueError("This application changed. Refresh to see its current status.")
        if not details.get("proof"):
            user_decision(row, status)
            return
        if status == "Applied manually":
            row.update(applied=row.get("applied") or today(), ever_applied=True)
        row.update(status=status, reason=reason, updated_day=today(), version=uuid4().hex, **details)
    update_records(directory, jobs, change)


def remaining(form, *, acknowledged=False):
    """Read current completion flags. Never fill, capture answers or reload on Continue."""
    page = form.page
    if reason := gate(page):
        return reason
    if not form.destination(page.url):
        return "unknown"
    check_identity(page, form.job, form.url)
    root = page.locator(FORMS[form.platform])
    if (root.count() != 1 or not root.is_visible() or not form.post_target(root.evaluate("f => f.action"))
            or not form.on_form):
        return "unknown"
    if root.locator('[contenteditable=true],iframe,[role=checkbox]:not(input),[role=radio]:not(input),'
                    '[role=combobox]:not(input,select,.select2-selection)').filter(visible=True).count():
        return "unknown"
    missing = False
    controls = inspect_form(root)
    if not controls:
        return "unknown"
    for control, info in controls:
        answered = control.evaluate(r"""e => {
            if (e.getAttribute('aria-invalid') === 'true') return false;
            if (['checkbox','radio'].includes(e.type)) {
                const group=e.closest('fieldset,[role=group],[role=radiogroup],.application-question');
                const items=Array.from((group || e.form).querySelectorAll('input')).filter(
                    i=>i.type===e.type && (e.name ? i.name===e.name : (group || i===e)));
                return items.some(i=>i.checked);
            }
            if (e.type==='file') return !!e.files.length ||
                !!e.closest('.file-upload')?.querySelector('[data-testid*=remove],.file-upload__filename');
            if (e.getAttribute('role')==='combobox') {
                const box=e.closest('[class*="value-container"],[class*="ValueContainer"]');
                return !!box?.querySelector('[class*="single-value"],[class*="singleValue"]') ||
                    (!!e.value && !box);
            }
            return !!e.value.trim() && (!e.validity || e.validity.valid);
        }""")
        label = info["question"] or info["label"]
        personal = info["sensitive"] or sensitive_question(label, [o[0] for o in info["options"]])
        if personal and not acknowledged:
            return "private"
        if info["required"] and not answered:
            if personal:
                return "private"
            if not label:
                return "unknown"
            missing = True
    if missing or root.evaluate("f => !!f.querySelector(':invalid,[aria-invalid=true]')"):
        return "missing"
    if form.button.count() != 1:
        return "unknown"
    return "ready"


def launch(directory, jobs, job, version, *, form_url=None):
    job = fresh_job(directory, job)
    target(job, form_url)
    uid = key(job)
    token = uuid4().hex
    rows = records(directory, jobs)
    editable(rows[uid])
    letter = scoped_letter(rows[uid], job)
    profile, revision = read_profile(directory)
    if rows[uid].get("revision") not in (None, revision) or rows[uid].get("letter_changed"):
        raise ValueError("Review your changes and update the application first.")
    if rows[uid].get("version") != version or used_today(rows) >= LIMIT:
        raise ValueError("Review changed or daily limit reached.")
    session = sessions.start(directory, uid)

    def state():
        return sessions.current(directory, uid, session)

    def report(reason):
        sessions.publish(directory, uid, session, reason)

    def active():
        if state() in sessions.ENDED | {"paused"}:
            raise ValueError("Please check the paused application.")

    def before_send():
        def reserve(current):
            if state() != "ready":
                raise ValueError("Please check the application again before sending.")
            if read_profile(directory)[1] != revision:
                raise ValueError("Your profile changed. Update this application before sending.")
            reserve_attempt(current, uid, version, token)
        update_records(directory, jobs, reserve)

    def watch():
        end = "closed"
        page = None
        try:
            with browser_page(visible=True) as page:
                form = HostedForm(page, job, form_url=form_url)
                form.check_active = active
                form.can_send = lambda: state() == "ready"
                try:
                    form.prepare(profile, assisted=True, letter=letter)
                    reason = remaining(form)
                except (ValueError, Error):
                    reason = gate(page) or "unknown"
                first_gate = reason in {"captcha", "login", "assessment", "code"} and not form.on_form
                if reason == "expired":
                    end = reason
                    return
                report(reason)
                receipt = page.get_by_text(SUCCESS).first
                already_visible = receipt.is_visible()
                form.before_send = before_send
                form.manual = True
                while not page.is_closed():
                    page.wait_for_timeout(500)
                    if page.is_closed():
                        break
                    current = state()
                    if current in sessions.ENDED:
                        return
                    if current == "paused":
                        continue
                    if form.sent:
                        if (form.accepted and not already_visible and receipt.is_visible()
                                and urlsplit(page.url).hostname == urlsplit(form.url).hostname):
                            decision(directory, jobs, uid, token, "Applied manually", "Employer receipt after manual submission.",
                                     proof=snapshot(page, directory, receipt=True, form=form))
                            return
                        continue
                    if current == "checking":
                        if (read_profile(directory)[1] != revision
                                or records(directory, jobs)[uid].get("version") != version):
                            end = "changed"
                            return
                        # After a wall, the application may have appeared for the first time.
                        # Only fill a pristine form. A form already shown is always read-only.
                        if first_gate and not gate(page) and form.destination(page.url):
                            root = page.locator(FORMS[form.platform])
                            if root.count() == 1 and root.is_visible():
                                first_gate = False
                                form.manual = False
                                try:
                                    if root.evaluate("""f=>[...f.elements].some(e=>
                                        e.matches('input:not([type=hidden],[type=submit],[type=button]),textarea,select')
                                        && (['checkbox','radio'].includes(e.type) ? e.checked : !!e.value))"""):
                                        form.inspect(assisted=True)
                                    else:
                                        form.fill_loaded(profile, assisted=True, letter=letter)
                                finally:
                                    form.manual = True
                        reason = remaining(form, acknowledged=True)
                        if reason == "expired":
                            end = reason
                            return
                        report(reason)
                    else:
                        reason = gate(page)
                        if reason == "expired":
                            end = reason
                            return
                        if reason and reason != current:
                            report(reason)
                    if form.send_error and not page.locator("#jobyukti-stopped").count():
                        page.evaluate("""() => {
                            const warning = document.createElement('div');
                            warning.id = 'jobyukti-stopped';
                            warning.setAttribute('role','alert');
                            warning.style.cssText='background:#fff0ca;color:#201900;padding:16px;text-align:center';
                            warning.textContent='JobYukti stopped this send. Check your latest answers and reopen the form.';
                            document.body.prepend(warning);
                            window.scrollTo(0,0);
                        }""")
        except Exception:
            # Never emit browser diagnostics. They can contain private answers.
            end = "closed" if page is not None and page.is_closed() else "failed"
        finally:
            report(end)
    Thread(target=watch, daemon=True).start()
