"""Local application journal. Each company and role shares one record."""
import csv
import io
import json
from datetime import datetime, timedelta, timezone
from tempfile import TemporaryDirectory
from pathlib import Path
from uuid import uuid4

import streamlit as st

from jobyukti.matching.actions import read_actions
from jobyukti.matching.review import HINTS, confirmed_answer, review
from jobyukti.profile.model import confirmed_facts
from jobyukti.storage import file_lock
from jobyukti.ui.wording import display_name

APPLIED = {"Applied", "Applied manually"}
UNCLEAR = "Unclear - check manually"


def needs_confirmation(row):
    # Older "I didn't" and Skip actions could leave a hidden lock on a skipped job.
    return row.get("status") == UNCLEAR or (
        row.get("status") not in APPLIED and bool(row.get("attempt_day") or row.get("ever_applied"))
    )


def locked(row):
    return row.get("status") in APPLIED or needs_confirmation(row)


def today():
    return datetime.now(timezone(timedelta(hours=5, minutes=30))).date().isoformat()


def key(job):
    return json.dumps([" ".join(job[field].casefold().split()) for field in ("employer", "title")])


def records(data_dir, jobs):
    path = data_dir / "applications.json"
    saved = json.loads(path.read_bytes()) if path.exists() else {}
    actions = read_actions(data_dir)
    priority = {"Saved": 0, "Skipped": 1, "Applied manually": 2}
    for job in sorted(jobs, key=lambda j: -priority.get(actions.get(j["_key"]), -1)):
        status = actions.get(job["_key"])
        if status in priority:
            saved.setdefault(key(job), dict(company=job["employer"], role=job["title"], url=job["url"],
                status=status, hint="Check requirements",
                applied="", deadline=job.get("deadline") or "", follow_up="", notes=""))
    return saved


def update_records(data_dir, jobs, change):
    with file_lock(data_dir / ".applications.lock"):
        rows = records(data_dir, jobs)
        result = change(rows)
        with TemporaryDirectory(dir=data_dir) as tmp:
            path = Path(tmp) / "applications.json"
            path.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf8")
            path.replace(data_dir / "applications.json")
        return result


_DECISION_FIELDS = ("status", "reason", "applied", "ever_applied", "updated_day", "reported_by")


def user_decision(row, status, *, applied_date=None, resolving=False):
    if locked(row) and not (resolving and needs_confirmation(row)):
        raise ValueError("This job already has an application or an unresolved attempt.")
    if status not in {"Applied manually", "Skipped"} or "undo" in row:
        raise ValueError("Undo the previous choice first.")
    row["undo"] = {k: row[k] for k in _DECISION_FIELDS if k in row}
    row.update(status=status, updated_day=today(), version=uuid4().hex, reported_by="user")
    if status == "Applied manually":
        row.update(ever_applied=True, applied=applied_date or today(), reason="Reported by you.")
    else:
        row.update(reason="Skipped by you.")


def undo_decision(data_dir, jobs, uid, version):
    def change(rows):
        row = rows[uid]
        if (row.get("version") != version or row.get("status") not in {"Applied manually", "Skipped"}
                or "undo" not in row or row.get("reported_by") != "user"):
            raise ValueError("This choice can no longer be undone. Check the current status.")
        previous = row.pop("undo")
        for name in _DECISION_FIELDS:
            row.pop(name, None)
        row.update(previous)
        row.setdefault("status", "Saved")
        row["version"] = uuid4().hex
    update_records(data_dir, jobs, change)


def undo_button(directory, jobs, uid, row):
    if "undo" in row and row.get("reported_by") == "user":
        label = "Undo Skip" if row["status"] == "Skipped" else "Undo I applied manually"
        if st.button(label, key="undo-" + uid + row["version"]):
            undo_decision(directory, jobs, uid, row["version"])
            st.rerun()


def confirm_outcome(data_dir, jobs, uid, version, applied):
    def change(rows):
        row = rows[uid]
        if row.get("version") != version or not needs_confirmation(row):
            raise ValueError("This application changed. Check its current status.")
        if applied:
            user_decision(row, "Applied manually", resolving=True,
                          applied_date=row.get("applied") or row.get("attempt_day") or today())
            return
        else:
            # Keep the complete prior record, including links to any saved evidence.
            history = row.pop("history", [])
            history.append(dict(row))
            for name in ("ever_applied", "attempt_day", "applied", "proof", "signature"):
                row.pop(name, None)
            row.update(status="Saved", history=history, reason="You can prepare this application again.")
        row.update(updated_day=today(), version=uuid4().hex)
    update_records(data_dir, jobs, change)


def ask_outcome(data_dir, jobs, uid, row):
    st.subheader("Did you apply?")
    yes, no = st.columns(2)
    version = row.get("version")
    for column, label, answer in ((yes, "Yes, I already applied", True), (no, "No, I haven't applied", False)):
        if column.button(label, key=f"outcome-{uid}-{version}-{answer}"):
            confirm_outcome(data_dir, jobs, uid, version, answer)
            st.rerun()


def save(data_dir, jobs, job, changes, *, expected_version=...):
    def apply(rows):
        row = rows.setdefault(key(job), {})
        if expected_version is not ... and row.get("version") != expected_version:
            raise ValueError("This application changed. Review its current status.")
        if needs_confirmation(row):
            raise ValueError("Please answer “Did you apply?” first.")
        if changes.get("status") in APPLIED | {"Skipped"}:
            status = "Skipped" if changes["status"] == "Skipped" else "Applied manually"
            user_decision(row, status, applied_date=changes.get("applied"))
        elif "status" in changes and locked(row):
            raise ValueError("This application is already recorded.")
        row.setdefault("status", "Saved")
        row.setdefault("hint", "Check requirements")
        row.setdefault("company", job["employer"])
        row.setdefault("role", job["title"])
        row.setdefault("url", job["url"])
        row.update({k: v for k,v in changes.items() if k in {"hint", "notes", "cover", "follow_up", "deadline"}})
        row["version"] = uuid4().hex
    update_records(data_dir, jobs, apply)


def application_form(data_dir, jobs, job, profile):
    uid = key(job)
    row = records(data_dir, jobs).get(uid, {})
    hint = HINTS[job["_match"].status]
    st.write(f"**Job match · {display_name(hint)}**")
    with st.expander("Review the requirements"):
        facts = confirmed_facts(profile)
        if not job["_items"]:
            st.info("Check the full posting. No requirements were identified.")
        for i, item in enumerate(job["_items"]):
            st.checkbox(item["text"], key=f"review-{job['_key']}-{i}")
            st.caption(("Required" if item["mandatory"] else "Optional") + " · " + confirmed_answer(item["text"], facts))
            st.text(item["evidence_quote"] or "Source quote unavailable. Check the full posting.")
    for warning in job["_match"].warnings:
        st.warning(warning)
    with st.expander("Full posting"):
        st.text(job.get("full_text") or job.get("description") or "See the employer page.")
    if needs_confirmation(row):
        return
    facts = confirmed_facts(profile)
    draft = f"Hello {job['employer']} team,\n\nI’m interested in the {job['title']} role."
    if skills := facts.get("Skills"):
        draft += " My skills include " + ", ".join(s.strip() for s in skills.split(",")[:3]).rstrip(".") + "."
    draft += "\n\nThank you for considering my application."
    if row.get("status") in APPLIED | {"Skipped"}:
        st.info(row["status"] + (" · Reported by you" if row.get("reported_by") == "user" else ""))
        undo_button(data_dir, jobs, uid, row)
    with st.form("application-" + uid, enter_to_submit=False):
        with st.expander("Cover note, dates and manual tracking"):
            cover = st.text_area("Cover note draft", row.get("cover", draft))
            notes = st.text_area("My notes", row.get("notes", ""))
            follow = st.date_input("Follow-up date", value=row.get("follow_up") or None)
            deadline = st.date_input("Application deadline", value=row.get("deadline") or job.get("deadline") or None)
            applied = st.date_input("Applied date", value=row.get("applied") or None, disabled=locked(row))
            edit = st.form_submit_button("Save notes and draft")
        mark = skip = False
        if not locked(row) and row.get("status") != "Skipped":
            st.caption("After you submit on the company website, record it here.")
            left, right = st.columns(2)
            mark = left.form_submit_button("I applied manually")
            skip = right.form_submit_button("Skip")
        if mark or skip or edit:
            changes = dict(hint=hint, notes=notes, cover=cover, follow_up=str(follow or ""), deadline=str(deadline or ""))
            if mark or skip:
                changes.update(status="Applied manually" if mark else "Skipped", applied=str(applied or today()))
            save(data_dir, jobs, job, changes, expected_version=row.get("version"))
            st.session_state.job_notice = ("Notes saved." if edit else
                f"{job['title']} at {job['employer']} recorded as {changes['status']}.")
            st.rerun()


def tracker(data_dir, jobs, profile):
    st.header("Application tracker")
    filters, sorting = st.columns(2)
    status = filters.selectbox("Filter by status", ["All", "Applied", "Applied manually", "Skipped", "Saved", "Ready to review",
                                               "Needs my input", "Unclear - check manually", "Failed"], format_func=display_name)
    sort = sorting.selectbox("Sort tracker by", ["Deadline, then job match", "Job match, then deadline"])
    rows = [r for r in records(data_dir, jobs).values() if status == "All" or r["status"] == status]
    by_url = {j["url"]: j for j in jobs}
    for row in rows:
        if job := by_url.get(row["url"]):
            match, _ = review(job, profile, data_dir)
            row["hint"] = HINTS[match.status]
    def order(row):
        deadline = row.get("deadline") or "9999-12-31"
        hint = list(HINTS.values()).index(row.get("hint", "Check requirements"))
        return (deadline, hint) if sort.startswith("Deadline") else (hint, deadline)
    fields = {"company":"Company", "role":"Role", "status":"Status", "hint":"Job match", "deadline":"Deadline",
              "applied":"Applied date", "follow_up":"Follow-up date", "notes":"Notes", "url":"Employer link"}
    table = [{label: display_name(r.get(k, "")) if k in {"status", "hint"} else r.get(k, "")
              for k, label in fields.items()} for r in sorted(rows, key=order)]
    if table:
        st.dataframe(table, hide_index=True, column_config={"Employer link":st.column_config.LinkColumn()})
        choices = {key(dict(employer=r["company"], title=r["role"])): r for r in rows if "undo" in r}
        if choices:
            uid = st.selectbox("Correct a manual choice", list(choices), format_func=lambda k:
                " · ".join(choices[k][f] for f in ("company", "role", "status")))
            undo_button(data_dir, jobs, uid, choices[uid])
    else:
        st.info("No applications with this status.")
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=fields.values())
    writer.writeheader()
    for row in table:
        writer.writerow({k:("'" + v if v.lstrip().startswith(("=", "+", "-", "@")) else v) for k,v in row.items()})
    st.download_button("Export tracker to CSV", output.getvalue(), "applications.csv", "text/csv")
