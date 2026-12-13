"""Durable review and one-shot submission using the tracker's company/role lock."""
import json
import re
from uuid import uuid4

from playwright.sync_api import Error as BrowserError

from jobyukti.application_forms import (HostedForm, browser_page, fingerprint, challenge, preview_field,
                                       option_labels, protected_field)
from jobyukti.matching.form_answers import CHOICES, manual_only
from jobyukti.discovery.store import read
from jobyukti.matching.review import allowed_by_posting, early_career
from jobyukti.profile.model import confirmed_facts
from jobyukti.profile.store import read_profile
from jobyukti.storage import file_lock
from jobyukti.ui.finder import in_india
from jobyukti.ui.tracker import APPLIED, UNCLEAR, key, locked, records, today, update_records

READY = "Ready to review"
INPUT = "Needs my input"
LIMIT = 10


def needs_private_review(row):
    return any(protected_field(f) and (f.get("required") or f.get("source") or f.get("value") is not None)
               for f in row.get("fields", []))


def review_fields(row):
    """Group legacy checkbox rows for display. Only the actual form supplies a missing legend."""
    result, seen = [], set()
    for raw in row["fields"]:
        f = dict(raw)
        name = f.get("name")
        if f["kind"] == "checkbox" and name:
            if name in seen:
                continue
            group = [g for g in row["fields"] if g["kind"] == "checkbox" and g.get("name") == name]
            if len(group) > 1:
                seen.add(name)
                f.update(label="Multiple selections", kind="checkbox_group", legacy=True,
                         required=any(g["required"] for g in group), options=[g["label"] for g in group])
        if (f["kind"] == "combobox" and not f.get("options") and not f.get("source")
                and not f.get("options_checked") and f["required"]):
            f["legacy"] = True
        if (not f["label"] or protected_field(f)
                or manual_only(f["label"], option_labels(f), row.get("company", "") if f["kind"] in CHOICES else "")):
            f["manual"] = True
        result.append(f)
    return result


def review_previews(rows, profile, revision):
    """Project current answers onto unsent forms. Never rewrite the journal or proof."""
    previews = {}
    for uid, row in rows.items():
        if locked(row) or not row.get("fields"):
            previews[uid] = row
            continue
        raw = review_fields(row)
        revoke = row.get("status") == READY and needs_private_review(row)
        refreshed = revoke or row.get("revision") != revision or any(f.get("legacy") for f in raw)
        fields = [preview_field(f, profile, refreshed) for f in raw]
        # Expiry or newly recognized wording can change a draft without a profile edit.
        if not refreshed and any(not old.get("failed_answer") and old.get("value") != new["value"]
                                 for old, new in zip(raw, fields)):
            refreshed = True
            fields = [preview_field(f, profile, True) for f in raw]
        preview = dict(row, fields=fields, refreshed=refreshed)
        if revoke:
            preview.update(status=INPUT, reason="Prepare again. Answer personal questions on the employer form.")
        if refreshed:
            # Only preparing the actual form can produce a new screenshot and approval.
            preview.update(signature="", screenshot="")
        previews[uid] = preview
    return previews


def auto_enabled(directory):
    path = directory / "auto-settings.json"
    return path.exists() and json.loads(path.read_bytes()).get("enabled") is True


def set_auto(directory, enabled):
    with file_lock(directory / ".applications.lock"):
        path = directory / "auto-settings.tmp"
        path.write_text(json.dumps({"enabled": bool(enabled)}), encoding="utf-8")
        path.replace(directory / "auto-settings.json")


def used_today(rows):
    day = today()
    return sum(r.get("attempt_day") == day or (r.get("status") in APPLIED and r.get("applied") == day)
               for r in rows.values())


def summary(rows):
    result = {"Applied": 0, "Needs my input": 0, "Failed": 0, "Unclear": 0}
    for r in rows.values():
        if r.get("applied") == today() and r["status"] in {"Applied", "Applied manually"}:
            result["Applied"] += 1
        elif r.get("updated_day") == today() and r["status"] == INPUT:
            result["Needs my input"] += 1
        elif r.get("updated_day") == today() and r["status"] in {"Failed", UNCLEAR}:
            result["Failed" if r["status"] == "Failed" else "Unclear"] += 1
    return result


def auto_fit(job, profile):
    facts = confirmed_facts(profile)
    years = job.get("graduation_years")
    if years:
        years = years if isinstance(years, list) else [years]
        if not all(re.fullmatch(r"20\d\d", str(y)) for y in years) or "2027" not in {str(y) for y in years}:
            return False
    body = job.get("full_text") or job.get("description") or ""
    if not facts.get("Institution") and (job.get("allowed_institutions") or job.get("excluded_institutions")
            or re.search(r"(?:allowed|excluded) institutions:|\b(?:IIT|IIIT|NIT)\b[^\n]*\bonly\b", body, re.I)):
        return False
    # The browsing filter tolerates unknown wording. Automatic mode hands ambiguous
    # cohort restrictions back to the candidate instead of inferring eligibility.
    for line in body.splitlines():
        if re.search(r"\b(?:graduat\w*|class of|batch|passing out)\b", line, re.I) and re.search(r"\b20\d\d\b", line):
            cohort = re.fullmatch(r"\s*[-•]?\s*(?:graduation years?|class of|batch of)\s*:?\s*(20\d\d)(?:\s*[-–]\s*(20\d\d))?(?: only)?[. ]*", line, re.I)
            if not cohort or not int(cohort[1]) <= 2027 <= int(cohort[2] or cohort[1]):
                return False
    return (job.get("status") == "Open" and in_india(job) and early_career(job)
            and bool(re.fullmatch(r"2027(?: \(expected\))?", facts.get("Graduation year", ""), re.I))
            and allowed_by_posting(job, facts.get("Institution", ""), True, True))


def fresh_job(directory, job):
    board, _, posting = job["_key"].partition("/")
    live = read(directory, board)["jobs"].get(posting)
    if not live or live["url"] != job["url"] or key(live) != key(job) or live["status"] in {"Closed", "Needs recheck"}:
        raise ValueError("The saved opening changed or needs an availability check.")
    return dict(live, _key=job["_key"])


def editable(row):
    if locked(row):
        raise ValueError("An application or submission attempt is already recorded for this company and role.")


def reserve_attempt(rows, uid, version, token):
    """Called under the journal lock when a submission request is about to leave."""
    current = rows[uid]
    editable(current)
    if current.get("version") != version:
        raise ValueError("The review changed. Reopen it before continuing.")
    if used_today(rows) >= LIMIT:
        raise ValueError("Daily limit reached.")
    current.update(version=token, status=UNCLEAR, attempt_day=today(), updated_day=today(),
                   reason="Did you apply?")


def update(directory, jobs, job, version, changes):
    def change(rows):
        row = rows.setdefault(key(job), dict(company=job["employer"], role=job["title"], url=job["url"],
                                             hint="Check requirements", deadline=job.get("deadline") or ""))
        editable(row)
        if row.get("version") != version:
            raise ValueError("The review changed. Reopen it before continuing.")
        row.update(changes, version=uuid4().hex, updated_day=today(), listing=job["_key"], url=job["url"])
        return dict(row)
    return update_records(directory, jobs, change)


def snapshot(page, directory):
    folder = directory / "application-proofs"
    folder.mkdir(mode=0o700, exist_ok=True)
    path = folder / (uuid4().hex + ".png")
    page.screenshot(path=path, full_page=True, timeout=8000)
    return str(path.relative_to(directory))


def prepare(directory, jobs, job, *, open_page=browser_page):
    old = records(directory, jobs).get(key(job), {})
    editable(old)
    profile, revision = read_profile(directory)
    changes = dict(status=INPUT, fields=[], screenshot="", reason="", revision=revision, signature="")
    opened = False
    try:
        job = fresh_job(directory, job)
        with open_page() as page:
            opened = True
            form = None
            try:
                form = HostedForm(page, job)
                fields = form.prepare(profile)
                changes.update(fields=fields, signature=fingerprint(fields))
                if any(field["required"] and field.get("manual") for field in fields):
                    changes["reason"] = "Answer the remaining questions yourself on the employer form."
                elif any(field["required"] and not field["source"] for field in fields):
                    changes["reason"] = "Confirm the unanswered fields in My profile, then prepare again."
                elif not form.verify_values():
                    changes["reason"] = "Check the fields JobYukti could not verify on the employer form."
                else:
                    changes["status"] = READY
            finally:
                if form is not None:
                    changes["fields"] = form.fields
                changes["screenshot"] = snapshot(page, directory)
    except (ValueError, BrowserError, OSError) as exc:
        changes.update(status="Failed" if isinstance(exc, OSError) or (not opened and isinstance(exc, BrowserError)) else INPUT,
                       reason=str(exc).splitlines()[0][:240])
    return update(directory, jobs, job, old.get("version"), changes)


def approve(directory, jobs, job, version, *, automatic=False, open_page=browser_page):
    row = records(directory, jobs).get(key(job), {})
    editable(row)
    if (row.get("version") != version or row.get("status") != READY or not row.get("signature")
            or needs_private_review(row)):
        raise ValueError("Prepare and review this form first.")
    if row["listing"] != job["_key"] or row["url"] != job["url"]:
        raise ValueError("Select the posting shown in the saved preview.")
    profile, revision = read_profile(directory)
    if row["revision"] != revision:
        return update(directory, jobs, job, version, dict(status=INPUT, reason="Profile changed. Prepare again."))
    token = uuid4().hex
    attempted = False
    proof = ""

    def check_before_send(rows):
        current = rows[key(job)]
        editable(current)
        if current.get("version") != version or current["status"] != READY or needs_private_review(current):
            raise ValueError("This review has changed.")
        latest = fresh_job(directory, job)
        if read_profile(directory)[1] != revision:
            raise ValueError("Profile changed. Prepare again.")
        if automatic and (not auto_enabled(directory) or not auto_fit(latest, profile)):
            raise ValueError("Auto-submit is off or the job needs your review.")
        if used_today(rows) >= LIMIT:
            raise ValueError("Daily limit reached.")

    def reserve(rows):
        check_before_send(rows)
        reserve_attempt(rows, key(job), version, token)

    def before_send():
        nonlocal attempted
        update_records(directory, jobs, reserve)
        attempted = True

    try:
        with open_page() as page:
            form = HostedForm(page, fresh_job(directory, job))
            fields = form.prepare(profile)
            if fingerprint(fields) != row["signature"]:
                return update(directory, jobs, job, version, dict(status=INPUT, reason="Form changed. Prepare again."))
            if challenge(page) or form.blocked_write or not form.verify_values() or not form.button.is_enabled() or not form.form.evaluate("f => f.checkValidity()"):
                return update(directory, jobs, job, version, dict(status=INPUT, reason="The form still needs input."))
            check_before_send(records(directory, jobs))
            form.before_send = before_send
            try:
                success = form.submit()
            finally:
                if attempted:
                    proof = snapshot(page, directory)
            if not attempted:
                return update(directory, jobs, job, version, dict(status=INPUT, reason="The form was not sent."))
    except (OSError, ValueError, BrowserError) as exc:
        if not attempted:
            if isinstance(exc, ValueError) and str(exc) in {"Daily limit reached.", "Auto-submit is off or the job needs your review."}:
                raise
            return update(directory, jobs, job, version, dict(status=INPUT, reason=str(exc).splitlines()[0][:240]))
        success = False

    def finish(rows):
        current = rows[key(job)]
        if current.get("version") != token:
            return current
        current.update(proof=proof, status="Applied" if success else UNCLEAR,
                       reason="Employer confirmed receipt." if success else "Receipt unclear. Check manually.")
        if success:
            current.update(applied=current["attempt_day"], ever_applied=True)
        return current
    return update_records(directory, jobs, finish)


def auto_next(directory, jobs):
    if not auto_enabled(directory):
        return
    rows = records(directory, jobs)
    profile, _ = read_profile(directory)
    for job in sorted(jobs, key=lambda j: not auto_fit(j, profile)):
        if job.get("status") == "Closed":
            continue
        previous = rows.get(key(job))
        if previous and (locked(previous) or needs_private_review(previous)):
            continue
        if previous and previous.get("status") != "Saved":
            if (previous.get("status") == READY and auto_fit(job, profile) and previous.get("listing") == job["_key"]
                    and used_today(rows) < LIMIT):
                row = previous if previous.get("signature") else prepare(directory, jobs, job)
                if row["status"] == READY:
                    approve(directory, jobs, job, row["version"], automatic=True)
                return
            continue
        if not auto_fit(job, profile) or used_today(rows) >= LIMIT:
            update(directory, jobs, job, (previous or {}).get("version"), dict(status=READY, signature="", fields=[],
                   reason="Manual review needed for the hard filters or daily limit."))
            return
        row = prepare(directory, jobs, job)
        if row["status"] == READY:
            approve(directory, jobs, job, row["version"], automatic=True)
        return
