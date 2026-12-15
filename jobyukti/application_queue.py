"""Durable review and one-shot submission using the tracker's company/role lock."""
import json
import re
from datetime import datetime, timezone
from PIL import Image, ImageDraw
from uuid import uuid4

from playwright.sync_api import Error as BrowserError

from jobyukti.application_forms import (HostedForm, browser_page, fingerprint, challenge, preview_field,
                                       is_letter, option_labels, protected_field, validate_letter)
from jobyukti.matching.form_answers import CHOICES, manual_only, neutral_start
from jobyukti.discovery.store import read
from jobyukti.matching.review import allowed_by_posting, early_career
from jobyukti.profile.model import confirmed_facts
from jobyukti.profile.store import read_profile
from jobyukti.storage import file_lock
from jobyukti.assistance_state import require_running, status as assistance_status
from jobyukti.privacy import private_kind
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
        if (f["kind"] in {"text", "textarea"} and not f.get("work_context")
                and neutral_start(f["label"]) and not protected_field(f)):
            f.pop("manual", None)
        if (not f["label"] or protected_field(f)
                or manual_only(f["label"], option_labels(f), row.get("company", "") if f["kind"] in CHOICES else "")):
            f["manual"] = True
        result.append(f)
    return result


def scoped_letter(row, job):
    if row.get("listing") == job["_key"] and row.get("url") == job["url"]:
        return row.get("letter")


def save_letter(directory, jobs, job, version, letter):
    """Keep the user's reviewed letter with this posting only. Recheck before use."""
    row = records(directory, jobs)[key(job)]
    if row.get("listing") != job["_key"] or row["url"] != job["url"]:
        raise ValueError("Check the job again before adding a letter.")
    fields = [f for f in row.get("fields", []) if is_letter(f)]
    if letter and (len(fields) != 1 or fields[0].get("manual") or protected_field(fields[0])
                   or letter["mode"] not in fields[0].get("letter_modes", ())):
        raise ValueError("Check which cover letter formats the employer accepts.")
    if letter:
        validate_letter(letter, fields[0].get("letter_types", []), read_profile(directory)[0])
    for field in fields:
        field.update(value=None, source="")
        for name in ("failed_answer", "digest", "uploaded", "upload_index"):
            field.pop(name, None)
    return update(directory, jobs, job, version, dict(
        letter=letter, fields=row.get("fields", []), status=INPUT, reason="Update the cover letter preview.",
        screenshot="", signature="", letter_changed=True))


def review_previews(rows, profile, revision):
    """Project current answers onto unsent forms. Never rewrite the journal or proof."""
    previews = {}
    for uid, row in rows.items():
        if locked(row) or not row.get("fields"):
            previews[uid] = row
            continue
        raw = review_fields(row)
        revoke = row.get("status") == READY and needs_private_review(row)
        refreshed = (revoke or row.get("letter_changed") or row.get("revision") != revision
                     or row.get("preview_failed", False) or any(f.get("legacy") for f in raw))
        fields = [preview_field(f, profile, refreshed, row.get("letter")) for f in raw]
        # Expiry or newly recognized wording can change a draft without a profile edit.
        if not refreshed and any(not old.get("failed_answer") and old.get("value") != new["value"]
                                 for old, new in zip(raw, fields)):
            refreshed = True
            fields = [preview_field(f, profile, True, row.get("letter")) for f in raw]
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
    if row.get("status") == "Skipped" and "undo" in row:
        raise ValueError("Undo Skip before preparing this application.")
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


def snapshot(page, directory, *, receipt=None, form=None):
    """Record only a local summary. Never capture employer pixels, user text or a URL query."""
    folder = directory / "application-proofs"
    folder.mkdir(mode=0o700, exist_ok=True)
    path = folder / (uuid4().hex + ".png")
    lines = ["JobYukti  /  " + datetime.now(timezone.utc).isoformat(timespec="seconds")]
    if form:
        lines.append(f"{form.platform}   /   Posting {form.job.get('posting_id', '')}")
    if receipt is None:
        fields = form.fields if form else []
        lines.extend(["Application preview - nothing sent", f"{sum(bool(f.get('source')) for f in fields)} of "
                      f"{len(fields)} fields filled. See View filled details for your answers."])
    else:
        lines.append("Employer confirmation detected" if receipt else "No verified receipt. Check before applying again.")
        if form:
            lines.append("Employer accepted request: " + ("yes" if form.accepted else "unconfirmed"))
    image = Image.new("RGB", (680, 155), "white")
    ImageDraw.Draw(image).multiline_text((18, 18), "\n".join(lines), fill="#132e3b", spacing=12)
    image.save(path)
    return str(path.relative_to(directory))


def prepare(directory, jobs, job, *, open_page=browser_page, form_url=None, expected_version=None):
    require_running(directory)
    old = records(directory, jobs).get(key(job), {})
    if expected_version is not None and expected_version != old.get("version"):
        raise ValueError("Review changed. Reopen this job to see your latest changes.")
    if old.get("letter") and not scoped_letter(old, job):
        raise ValueError("Check your saved cover letter. It belongs to another posting.")
    editable(old)
    profile, revision = read_profile(directory)
    changes = dict(status=INPUT, fields=[], screenshot="", reason="", revision=revision,
                   signature="", form_url="", preview_failed=False, assisted_url=form_url or "")
    letter = scoped_letter(old, job)
    if "letter" in old:
        changes.update(letter=letter, letter_changed=False)
    opened = False
    try:
        job = fresh_job(directory, job)
        with open_page() as page:
            opened = True
            form = None
            try:
                form = HostedForm(page, job, form_url=form_url)
                form.check_active = lambda: require_running(directory)
                fields = form.prepare(profile, letter=letter)
                changes.update(fields=fields, signature=fingerprint(fields), form_url=form.url)
                if any(field["required"] and field.get("manual") for field in fields):
                    changes["reason"] = "Answer the remaining questions yourself on the employer form."
                elif any(field["required"] and not field["source"] for field in fields):
                    changes["reason"] = "Answer the remaining questions here or on the company website."
                elif not form.verify_values():
                    changes["reason"] = "Check the fields JobYukti could not verify on the employer form."
                else:
                    changes["status"] = READY
            finally:
                if form is not None:
                    changes["fields"] = [f for f in form.fields if not private_kind(
                        f["label"], f["kind"], f.get("name"), *option_labels(f))]
                changes["screenshot"] = snapshot(page, directory, form=form)
    except (ValueError, BrowserError, OSError) as exc:
        changes["preview_failed"] = True
        if old.get("fields") and old.get("url") == job["url"]:
            changes.update(fields=old["fields"], screenshot="", signature="", form_url="",
                           letter_changed=bool(old.get("letter_changed")))
        changes.update(status="Failed" if isinstance(exc, OSError) or (not opened and isinstance(exc, BrowserError)) else INPUT,
                       reason="Check the separate transfer of your resume." if "separate transfer" in str(exc)
                       else "Please check the employer form in a browser.")
    require_running(directory)
    return update(directory, jobs, job, old.get("version"), changes)


def approve(directory, jobs, job, version, *, automatic=False, open_page=browser_page):
    require_running(directory)
    if automatic:
        raise ValueError("Auto-submit is off. Review this application yourself.")
    row = records(directory, jobs).get(key(job), {})
    editable(row)
    if (row.get("version") != version or row.get("status") != READY or not row.get("signature")
            or needs_private_review(row)):
        raise ValueError("Prepare and review this form first.")
    if row["listing"] != job["_key"] or row["url"] != job["url"]:
        raise ValueError("Select the posting shown in the saved preview.")
    profile, revision = read_profile(directory)
    if row["revision"] != revision:
        return update(directory, jobs, job, version, dict(status=INPUT, signature="", screenshot="",
                                                       reason="Profile changed. Review your new preview."))
    token = uuid4().hex
    attempted = False
    proof = ""

    def check_before_send(rows):
        require_running(directory)
        if assistance_status(directory, key(job)):
            raise ValueError("Please close the assisted window and return to review.")
        current = rows[key(job)]
        editable(current)
        if current.get("version") != version or current["status"] != READY or needs_private_review(current):
            raise ValueError("This review has changed.")
        fresh_job(directory, job)
        if read_profile(directory)[1] != revision:
            raise ValueError("Profile changed. Prepare again.")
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
            form = HostedForm(page, fresh_job(directory, job), form_url=row.get("form_url"))
            form.check_active = lambda: require_running(directory)
            fields = form.prepare(profile, letter=scoped_letter(row, job))
            if fingerprint(fields) != row["signature"]:
                return update(directory, jobs, job, version, dict(status=INPUT, signature="", screenshot="",
                                                               reason="The form changed. Review your new preview."))
            if challenge(page) or form.blocked_write or not form.verify_values() or not form.button.is_enabled() or not form.form.evaluate("f => f.checkValidity()"):
                return update(directory, jobs, job, version, dict(status=INPUT, reason="The form still needs input."))
            check_before_send(records(directory, jobs))
            form.before_send = before_send
            success = False
            try:
                success = form.submit()
            finally:
                if attempted:
                    proof = snapshot(page, directory, receipt=success, form=form)
            if not attempted:
                return update(directory, jobs, job, version, dict(status=INPUT, reason="The form was not sent."))
    except (OSError, ValueError, BrowserError) as exc:
        if not attempted:
            if isinstance(exc, ValueError) and str(exc) in {"Daily limit reached.", "Auto-submit is off or the job needs your review."}:
                raise
            return update(directory, jobs, job, version, dict(status=INPUT, reason="Check your form before continuing."))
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
    """Legacy callers can prepare a draft only, even with an older enabled setting."""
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
            continue
        if not auto_fit(job, profile) or used_today(rows) >= LIMIT:
            update(directory, jobs, job, (previous or {}).get("version"), dict(status=READY, signature="", fields=[],
                   reason="Manual review needed for the hard filters or daily limit."))
            return
        prepare(directory, jobs, job)
        return
