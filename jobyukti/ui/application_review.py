"""Review field provenance, control automatic applications and inspect receipts."""
import logging
from datetime import date
from threading import Event, Thread

import streamlit as st

from jobyukti.application_forms import norm, option_labels, protected_field
from jobyukti.matching.form_answers import (
    CHOICES, MULTIPLE, choice_fact, contact_field, exclusive_option, manual_only,
    needs_reconfirmation, selection_valid,
)
from jobyukti.application_queue import (INPUT, READY, approve, auto_enabled, auto_next,
                                        prepare, review_previews, set_auto, used_today)
from jobyukti.assisted import launch, decision
from jobyukti.profile.store import read_profile, save_profile
from jobyukti.ui.discovery import saved_jobs
from jobyukti.ui.tracker import APPLIED, ask_outcome, key, needs_confirmation, records


class AutoWorker:
    def __init__(self, directory):
        self.directory = directory
        self.wake = Event()
        self.error = ""
        Thread(target=self.run, daemon=True, name="JobYukti auto-submit").start()

    def run(self):
        while True:
            try:
                if auto_enabled(self.directory):
                    auto_next(self.directory, saved_jobs(self.directory))
                self.error = ""
            except Exception as exc:
                self.error = str(exc).splitlines()[0] or type(exc).__name__
                logging.getLogger(__name__).exception("Auto-submit queue paused for this cycle")
            self.wake.wait(30)
            self.wake.clear()


@st.cache_resource
def worker(directory):
    return AutoWorker(directory)


def settings(directory):
    st.header("Settings")
    st.subheader("Automatic applications")
    st.write("When enabled, JobYukti can submit matching applications without asking you first. The daily limit is 10.")
    enabled = auto_enabled(directory)
    def change_mode():
        set_auto(directory, st.session_state.automatic_submission)
        if st.session_state.automatic_submission:
            worker(directory).wake.set()
    st.toggle("Auto-submit", value=enabled, key="automatic_submission",
              on_change=change_mode,
              help="Check saved jobs in the background while JobYukti is running. Submit complete, matching forms.")
    st.caption(f"{used_today(records(directory, saved_jobs(directory)))} of 10 daily slots used.")
    with st.expander("System details"):
        st.success("Local storage is ready.")


def render_queue(directory):
    st.header("Needs my help")
    queue_panel(directory)


def toggle_choice(keys, options, index):
    if st.session_state.get(keys[index]):
        for i, key in enumerate(keys):
            if (i != index and st.session_state.get(key)
                    and (exclusive_option(options[index]) or exclusive_option(options[i]))):
                st.session_state[key] = False


def answer_questions(directory, profile, revision, fields, uid, *, optional=False):
    responses = []
    for i, field in enumerate(fields):
        label, kind = field["label"], field["kind"]
        options = option_labels(field)
        prefix = f"answer-{uid}-{revision}-{optional}-{i}-{label}-{options}"
        if not label or protected_field(field):
            st.caption(f"{label or 'Unclear question'} · Answer this yourself on the employer form. JobYukti will leave it blank.")
            continue
        if field.get("legacy"):
            st.caption(f"{label} · Click Prepare again to read the choices.")
            continue
        if field.get("manual") or manual_only(label, options) or kind == "checkbox":
            st.caption(f"{label or 'Unnamed question'} · Answer this on the employer form. It will not be reused.")
            continue
        if kind == "file":
            where = "Profile" if "resume" in norm(label) or norm(label) in {"cv", "résumé"} else "the employer form"
            st.caption(f"{label} · Add this in {where}")
            continue
        if contact := contact_field(label):
            st.caption(f"{label} · Update {contact} in Profile → About me")
            continue
        old = profile["facts"].get("Choice: " + label)
        if old and sorted(old["options"]) != sorted(options):
            st.info("The choices have changed. Please choose again.")
        elif not old and kind in CHOICES and options and "Form: " + label in profile["facts"]:
            st.caption("Your earlier answer did not include the choices. Please check the options below.")
        for key in ("Choice: " + label, "Form: " + label):
            if key in profile["facts"] and needs_reconfirmation(key, profile["facts"][key]):
                st.info("Please confirm your current experience. Confirm it again every 90 days.")
                break
        if kind in CHOICES and (not options or len(set(options)) != len(options)):
            st.caption(f"{label} · Check these choices on the employer form.")
            continue
        if kind in MULTIPLE:
            # One selection per checkbox makes exclusive choices unambiguous.
            st.write(label)
            keys = [f"{prefix}-{j}" for j in range(len(options))]
            selected = [o for j, o in enumerate(options) if st.checkbox(
                o, key=keys[j], on_change=toggle_choice, args=(keys, options, j))]
        else:
            if kind == "radio":
                value = st.radio(label, options, index=None, key=prefix)
            elif kind in CHOICES:
                value = st.selectbox(label, options, index=None, key=prefix)
            else:
                value = st.text_input(label, placeholder="Enter your answer", key=prefix).strip()
            selected = [value] if value else []
        responses.append((field, selected))
    if not responses:
        return
    st.caption("Only the answers you choose and save will be reused.")
    button = "Save optional answers" if optional else "Confirm and save answers"
    if st.button(button, key=f"save-answers-{uid}-{revision}-{optional}"):
        changed = False
        for field, selected in responses:
            if not selected:
                continue
            label, kind = field["label"], field["kind"]
            if kind in CHOICES:
                options = option_labels(field)
                if not selection_valid(options, selected, kind in MULTIPLE, field.get("minimum", 1), field.get("maximum")):
                    st.warning(f"Check how many choices you can select for {label}.")
                    return
                profile["facts"]["Choice: " + label] = choice_fact(options, selected, kind in MULTIPLE)
            else:
                profile["answers"][label] = selected[0]
                profile["facts"]["Form: " + label] = dict(value=selected[0], source="Needs my help",
                    confirmed_on=date.today().isoformat(), expires_on=None)
            changed = True
        if not changed:
            st.info("Choose an answer first.")
            return
        save_profile(directory, profile, revision)
        st.rerun()


def preview_details(directory, profile, revision, row, uid):
    fields = row["fields"]
    if row.get("refreshed"):
        st.info("Updated from your profile. Click Prepare again to check these details on the employer form.")
    missing = [f for f in fields if f["state"] == "Missing answer"]
    optional = [f for f in fields if f["state"] == "Optional question"]
    failed = [f for f in fields if f["state"] == "Autofill failed"]
    if failed:
        st.warning("Autofill failed · Check these fields on the employer form.")
        for field in failed:
            st.text(field["label"] or "Field without a name")
    if missing:
        st.markdown("**Missing answers**")
        answer_questions(directory, profile, revision, missing, uid)
    if optional:
        with st.expander(f"Optional questions ({len(optional)}) · You can leave these blank"):
            for field in optional:
                if field["kind"] == "file":
                    st.caption(f"{field['label']} · Add it on the employer form if you want.")
            if questions := [f for f in optional if f["kind"] != "file"]:
                answer_questions(directory, profile, revision, questions, uid, optional=True)


@st.fragment(run_every="30s")
def queue_panel(directory):
    jobs = saved_jobs(directory)
    if auto_enabled(directory) and (error := worker(directory).error):
        st.warning(error)
    profile, revision = read_profile(directory)
    rows = review_previews(records(directory, jobs), profile, revision)
    choices = {uid: row for uid, row in rows.items() if row.get("url")}
    if not choices:
        st.info("Choose a job in Jobs and click Prepare application.")
        return
    uid = st.selectbox("Application", sorted(choices, key=lambda k: choices[k]["status"] not in {READY, INPUT}),
        key="review_selection", format_func=lambda k: f"{choices[k]['company']} · {choices[k]['role']} · {choices[k]['status']}")
    row = rows[uid]
    st.subheader(row["company"] + " · " + row["role"])
    if needs_confirmation(row):
        ask_outcome(directory, jobs, uid, row)
        if row.get("proof"):
            with st.expander("After submission"):
                st.image(str(directory / row["proof"]))
        return
    elif row.get("reason") and row["status"] != INPUT:
        st.info(row["reason"])
    elif row.get("reason") and not row["reason"].startswith("Confirm the unanswered"):
        with st.expander("Why this form needs help"):
            st.text(row["reason"])
    st.link_button("Open employer form", row["url"])
    if fields := row.get("fields"):
        if row["status"] not in APPLIED and row["status"] != "Skipped":
            preview_details(directory, profile, revision, row, uid)
        with st.expander("Filled answers and sources"):
            st.table([{"Field": f["label"], "Required": "Yes" if f["required"] else "No",
                   "Status": f.get("state", "Filled" if f["source"] else "Left blank"),
                   "Value": (" · ".join(f["value"]) if isinstance(f["value"], list) else f["value"]) if f["source"] else "—",
                   "Source": f["source"] or "—"} for f in fields])
    for field, caption in (("screenshot", "Form preview"), ("proof", "After submission")):
        if row.get(field):
            with st.expander(caption):
                st.image(str(directory / row[field]))
    job = next((j for j in jobs if key(j) == uid and j["url"] == row["url"]), None)
    version = row.get("version")
    if row["status"] in APPLIED:
        return
    actions = st.columns(2)
    if actions[0].button("I applied manually", key="manual_" + uid):
        decision(directory, jobs, uid, version, "Applied manually", "Confirmed by you.")
        st.rerun()
    if actions[1].button("Skip", key="dismiss_" + uid):
        decision(directory, jobs, uid, version, "Skipped", "Dismissed by you.")
        st.rerun()
    if job:
        if st.button("Fill for me, I'll submit", type="primary"):
            launch(directory, jobs, job, version)
            st.rerun()
    if not version or job is None or row["status"] == "Skipped":
        return
    with st.container(key="review_" + row["version"]):
        if st.button("Prepare again", key="prepare_" + row["version"]):
            prepare(directory, jobs, job)
            st.rerun()
        if st.button("Approve", key="approve_" + row["version"], disabled=row["status"] != READY or not row.get("signature") or used_today(rows) >= 10,
                     help="Submit this reviewed application once."):
            approve(directory, jobs, job, row["version"])
            st.rerun()
