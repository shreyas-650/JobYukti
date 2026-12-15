"""Review field provenance, control automatic applications and inspect receipts."""
import base64
import hashlib
import logging
from datetime import date

import streamlit as st
from jobyukti import assistance_state as sessions

from jobyukti.application_forms import is_letter, norm, option_labels, protected_field, validate_letter
from jobyukti.matching.form_answers import (
    CHOICES, MULTIPLE, choice_fact, contact_field, exclusive_option, manual_only,
    education_key, needs_reconfirmation, selection_valid, wording,
)
from jobyukti.application_queue import (INPUT, READY, approve, prepare, review_previews, save_letter, used_today)
from jobyukti.matching.employment import detail
from jobyukti.assisted import launch, decision
from jobyukti.profile.store import read_profile, save_profile
from jobyukti.ui.discovery import saved_jobs
from jobyukti.ui.tracker import APPLIED, ask_outcome, key, needs_confirmation, records, undo_button
from jobyukti.ui.website import website_controls
from jobyukti.ui.wording import display_name, display_text, show_problem


def settings(directory):
    st.header("Settings")
    st.subheader("Automatic applications")
    st.toggle("Auto-submit", value=False, disabled=True)
    st.caption("Only you can send an application.")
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


def answer_questions(directory, profile, revision, fields, uid, pending, *, optional=False):
    responses = []
    for i, field in enumerate(fields):
        label, kind = display_text(field["label"]), field["kind"]
        options = option_labels(field)
        prefix = f"answer-{uid}-{revision}-{optional}-{i}-{label}-{options}"
        if not label or protected_field(field):
            reason = "Personal or consent question" if label else "Unclear question"
            st.caption(f"{label or 'Unnamed field'} · {reason}. Answer this yourself on the employer form.")
            continue
        if field.get("legacy"):
            st.caption(f"{label} · Check the choices on the company website.")
            continue
        employment = detail(wording(label))
        if employment and (employment == "Pay" or employment in profile["facts"] or
                           employment not in {"Current employer", "Current job title"} or kind in CHOICES):
            st.caption(f"{label} · Check Employment and pay in Profile, or answer on the company website.")
            continue
        if education_key(label) or field.get("education_end_year"):
            st.caption(f"{label} · Check your education in Profile or choose the answer on the company website.")
            continue
        if field.get("manual") or manual_only(label, options) or kind == "checkbox":
            st.caption(f"{label or 'Unnamed question'} · Answer this on the employer form. It will not be reused.")
            continue
        if kind == "file":
            where = "Profile" if "resume" in norm(label) or norm(label) == "cv" else "the employer form"
            st.caption(f"{label} · Add this in {where}")
            continue
        if contact := contact_field(label):
            st.caption(f"{label} · No matching contact detail. Update {contact} in Profile → About me")
            continue
        old = profile["facts"].get("Choice: " + label)
        if old and sorted(old["options"]) != sorted(options):
            st.info("The choices have changed. Please choose again.")
        elif not old and kind in CHOICES and options and "Form: " + label in profile["facts"]:
            st.caption("Your earlier answer did not include the choices. Please check the options below.")
        for key in ("Choice: " + label, "Form: " + label):
            if key in profile["facts"] and needs_reconfirmation(key, profile["facts"][key]):
                st.info("Please check this answer again. Answers about work and availability expire after 90 days.")
                break
        if kind in CHOICES and (not options or len(set(options)) != len(options)):
            st.caption(f"{label} · Check these choices on the employer form.")
            continue
        if optional:
            st.caption("No confirmed answer matches these choices." if options else "No matching confirmed answer.")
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
        if selected:
            pending.add("answers")
    if not responses:
        return
    st.caption("Only the answers you choose and save will be reused.")
    button = "Save optional answers" if optional else "Confirm and save answers"
    if st.button(button, key=f"save-answers-{uid}-{revision}-{optional}",
                 type="secondary" if optional else "primary"):
        if other_edits(uid, optional):
            st.warning("Finish one set of changes at a time. Clear the other draft before saving.")
            return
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
        if read_profile(directory)[0] != profile:
            raise ValueError("Save could not be verified. Please check your profile.")
        st.session_state.pop("editing_preview", None)
        st.rerun()
    return True


def drafts(uid):
    _, revision, version = st.session_state["editing_preview"]
    for name, value in st.session_state.items():
        if name.startswith(f"answer-{uid}-{revision}-") and value:
            yield ("optional" if "-True-" in name else "required"), value
        if name.startswith(f"letter-{uid}-{version}-") and name.endswith(("-text", "-upload")) and value:
            yield "letter", value


def other_edits(uid, optional=None):
    current = "letter" if optional is None else "optional" if optional else "required"
    return any(group != current for group, _ in drafts(uid))


def letter_editor(directory, jobs, job, row, uid, field, pending):
    version = row.get("version")
    prefix = f"letter-{uid}-{version}"
    letter = row.get("letter")
    modes = field.get("letter_modes", []) if field else []
    if letter:
        if letter["mode"] == "text":
            st.text(letter["content"])
        else:
            saved = base64.b64decode(letter["content"])
            st.download_button("Review " + letter["name"], saved,
                               file_name=letter["name"], key=prefix + "-saved")
            if letter["name"].lower().endswith(".txt"):
                st.text(saved.decode("utf-8-sig", errors="replace"))
        if row.get("letter_changed"):
            st.info("Your letter is saved. The preview still needs to be checked.")
        elif field and field.get("source") and field.get("state") == "Filled" and row.get("signature"):
            st.success("Cover letter verified on the preview form.")
        else:
            st.warning("Cover letter not verified. Check the employer form or update the preview.")
        if st.button("Remove cover letter", key=prefix + "-remove", disabled=bool(list(drafts(uid)))):
            save_letter(directory, jobs, job, version, None)
            st.session_state.pop("editing_preview", None)
            st.rerun()
    if not modes:
        st.caption("Add your letter on the company website if the preview shows no formats.")
        return
    st.caption("Only for this job. Saving your letter updates the preview.")
    mode = st.radio("How would you like to add it?", modes, horizontal=True,
                    format_func=lambda m: "Upload a file" if m == "file" else "Write text",
                    key=prefix + "-mode") if len(modes) > 1 else modes[0]
    if mode == "file":
        st.caption("Accepted files · " + ", ".join(field["letter_types"]).upper())
        file = st.file_uploader("Upload cover letter", key=prefix + "-upload", max_upload_size=10)
        if file is None:
            return
        pending.add("letter")
        raw = file.getvalue()
        draft = dict(mode=mode, name=file.name, content=base64.b64encode(raw).decode())
        try:
            validate_letter(draft, field["letter_types"], read_profile(directory)[0])
        except ValueError as exc:
            st.warning(str(exc))
            return
        st.download_button("Review " + file.name, raw, file_name=file.name, key=prefix + "-review")
        if file.name.lower().endswith(".txt"):
            st.text(raw.decode("utf-8", errors="replace"))
    else:
        body = st.text_area("Write your cover letter", height=180, key=prefix + "-text")
        if not body.strip():
            return
        pending.add("letter")
        st.text(body)
        draft = dict(mode=mode, content=body.replace("\r\n", "\n"))
    token = hashlib.sha256(repr(draft).encode()).hexdigest()
    reviewed = st.checkbox("I checked this letter for this job.", key=prefix + token)
    if st.button("Save cover letter", key=prefix + "-save", disabled=not reviewed or other_edits(uid)) and reviewed:
        save_letter(directory, jobs, job, version, draft)
        st.session_state.pop("editing_preview", None)
        st.rerun()


def preview_details(directory, profile, revision, row, uid, jobs, job, pending):
    fields = row["fields"]
    letters = [f for f in fields if is_letter(f)]
    editor = job and len(letters) == 1 and not letters[0].get("manual") and not protected_field(letters[0])
    missing = [f for f in fields if f["state"] == "Missing answer" and not (editor and is_letter(f))]
    optional = [f for f in fields if f["state"] == "Optional question" and not (is_letter(f) and row.get("letter"))]
    failed = [f for f in fields if f["state"] == "Autofill failed"]
    if failed:
        st.warning("Some answers didn't stay filled. Check them on the company form.")
        for field in failed:
            if field.get("city_picker"):
                st.text("Current location · Type your city and select it from the list on the company form.")
            else:
                st.text(display_text(field["label"]) or "Field without a name")
    answering = False
    if missing:
        st.markdown(f"**Required questions left · {len(missing)}**")
        answering = answer_questions(directory, profile, revision, missing, uid, pending)
    if optional:
        with st.expander(f"Optional questions ({len(optional)}) · You can leave these blank"):
            for field in optional:
                if is_letter(field) and editor:
                    st.markdown("**Cover letter (optional)**")
                    letter_editor(directory, jobs, job, row, uid, field, pending)
                elif field["kind"] == "file":
                    st.caption(f"{display_text(field['label'])} · Add it on the employer form if you want.")
            if questions := [f for f in optional if f["kind"] != "file" and not (editor and is_letter(f))]:
                answer_questions(directory, profile, revision, questions, uid, pending, optional=True)
    if job and (row.get("letter") or (editor and letters[0]["required"])):
        st.markdown("**Cover letter**")
        letter_editor(directory, jobs, job, row, uid, letters[0] if editor else None, pending)
    return answering


def queue_panel(directory):
    try:
        review_panel(directory)
    except Exception as exc:
        logging.getLogger(__name__).warning("Review action stopped (%s)", type(exc).__name__)
        show_problem(exc if isinstance(exc, ValueError) else ValueError("Please check the employer form and try again."))


HELP = {
    "opening": "Opening the company form. Wait for it to load.",
    "checking": "Checking the open form. Your edits stay in place.",
    "login": "Sign in on the company website. Then click Continue here.",
    "captcha": "Complete the human check in the company window. Then click Continue here.",
    "code": "Enter the verification code on the company website only. Then click Continue here.",
    "assessment": "Complete the assessment yourself on the company website. Then click Continue here.",
    "private": "Check personal questions and declarations in the company window. Then click Continue here.",
    "missing": "Complete the required fields in the company window. Then click Continue here.",
    "unknown": "Check the company form yourself, including your resume and any cover letter. "
               "Click Continue to check again. If the form still can't be read, cancel and use Open company website.",
    "paused": "Your form is paused. Click Continue to check it again.",
    "ready": "Check all answers and files. If everything is correct, click Submit yourself in the company window.",
    "closed": "The browser was closed.",
    "cancelled": "You cancelled this application window.",
    "expired": "Your session on the company website expired.",
    "restarted": "JobYukti restarted and lost its connection to the browser.",
    "failed": "JobYukti lost contact with the company window.",
    "changed": "Your profile or preview changed. Check the new details first.",
}


@st.fragment(run_every=1.5)
def assistance_panel(directory, jobs, job, uid, version):
    row = records(directory, jobs).get(uid, {})
    state = sessions.status(directory, uid)
    if not state or row.get("version") != version or needs_confirmation(row):
        st.rerun()
    stopped = sessions.paused(directory)
    heading = row["company"] + " · " + row["role"]
    if state in sessions.ENDED:
        st.warning(f"{heading} — {HELP[state]}")
        st.caption("Reopen checks the form and fills confirmed answers again. The website may have lost your edits. "
                   "If you might have sent the form, check with the employer before reopening.")
        if job and state != "changed" and st.button("Reopen", type="primary", disabled=stopped):
            launch(directory, jobs, job, version, form_url=row.get("form_url") or row.get("assisted_url"))
            st.rerun()
        if st.button("Back to review"):
            sessions.command(directory, uid, "dismiss")
            st.session_state.pop("opened_form", None)
            st.rerun()
        return
    if stopped:
        st.warning(f"{heading} — Paused. Click Allow Continue in the sidebar first.")
    elif state == "ready":
        st.success(f"{heading} — {HELP[state]}")
    else:
        st.warning(f"{heading} — {HELP[state]}")
    if state in sessions.WAITING and st.button("Continue", type="primary", disabled=stopped):
        sessions.command(directory, uid, "continue")
        st.rerun()
    if st.button("Cancel"):
        sessions.command(directory, uid, "cancel")
        st.rerun()


def review_panel(directory):
    jobs = saved_jobs(directory)
    profile, revision = read_profile(directory)
    rows = review_previews(records(directory, jobs), profile, revision)
    choices = {uid: row for uid, row in rows.items() if row.get("url")}
    if not choices:
        st.info("Open Jobs, choose a job and click Apply.")
        return
    # Changing the status changes the displayed option. Keep the actual job ID
    # outside the widget so a refresh cannot quietly switch to the first job.
    ordered = sorted(choices, key=lambda k: choices[k]["status"] not in {READY, INPUT})
    wanted = st.session_state.get("review_selection")
    def remember_selection():
        st.session_state.review_selection = st.session_state.review_picker
    if wanted in ordered:
        st.session_state.review_picker = wanted
    uid = st.selectbox("Application", ordered, on_change=remember_selection,
        key="review_picker", format_func=lambda k: f"{choices[k]['company']} · {choices[k]['role']} · {display_name(choices[k]['status'])}")
    st.session_state.review_selection = uid
    row = rows[uid]
    st.subheader(row["company"] + " · " + row["role"])
    st.link_button("Open company website", row["url"])
    if needs_confirmation(row):
        ask_outcome(directory, jobs, uid, row)
        if row.get("proof"):
            with st.expander("After submission"):
                st.image(str(directory / row["proof"]))
        return
    elif row.get("reason") and row["status"] in APPLIED | {"Skipped"}:
        st.info(row["reason"])
    elif row.get("reason") and not row.get("fields") and not row["reason"].startswith("Open this unsupported"):
        st.warning("Please check the company form. Some details may need your help.")
        with st.expander("Show error details"):
            st.text(row["reason"])
    job = next((j for j in jobs if key(j) == uid and j["url"] == row["url"]), None)
    done = row["status"] in APPLIED or row["status"] == "Skipped"
    if not done and sessions.status(directory, uid):
        assistance_panel(directory, jobs, job, uid, row.get("version"))
        return
    if not done and sessions.paused(directory):
        st.info("Click Allow Continue in the sidebar to review this form again.")
        return
    previous = st.session_state.get("editing_preview")
    if not done and previous and previous[0] == uid and previous[1:] != (revision, row.get("version")):
        conflict = "review-conflict-" + uid
        if values := st.session_state.get(conflict) or list(drafts(uid)):
            st.session_state[conflict] = values
            st.warning("This application changed elsewhere. Copy your draft before loading the new version.")
            if st.button("Discard draft and reload"):
                st.session_state.pop("editing_preview")
                st.session_state.pop(conflict)
                st.rerun()
            for _, value in values:
                st.text(getattr(value, "name", value))
            return
    st.session_state.editing_preview = (uid, revision, row.get("version"))
    pending = set()
    answering = False
    if fields := row.get("fields"):
        if not done:
            answering = preview_details(directory, profile, revision, row, uid, jobs, job, pending)
            if "separate transfer" in row.get("reason", ""):
                st.warning("Check your resume on the employer form. The preview could not verify its upload.")
            if any(f.get("parser_skipped") and f["state"] == "Filled" for f in fields):
                st.caption("Your resume is attached. Lever may say it couldn't read it because JobYukti used your saved answers.")
        with st.expander("View filled details"):
            st.table([{"Field": display_text(f["label"]), "Required": "Yes" if f["required"] else "No",
                   "Status": f.get("state", "Filled" if f["source"] else "Left blank"),
                   "Value": (" · ".join(f["value"]) if isinstance(f["value"], list) else f.get("selected_city") or f["value"]) if f["source"] else "—",
                   "From": f["source"].removeprefix("profile.json → ").removeprefix("Choice: ").removeprefix("Form: ") or "—"} for f in fields])
    elif job and not done and row.get("letter"):
        letter_editor(directory, jobs, job, row, uid, None, pending)
    if pending:
        if "letter" in pending:
            st.info("Save the new letter above, or clear the new text or file to keep the previous version.")
        if "answers" in pending:
            st.info("Save your new answers above or clear them before continuing.")
        return
    for field, caption in (("screenshot", "Form preview"), ("proof", "After submission")):
        if row.get(field):
            with st.expander(caption):
                st.image(str(directory / row[field]))
    version = row.get("version")
    if done:
        undo_button(directory, jobs, uid, row)
        return
    form_url = website_controls(job, primary=not answering) if job else ""
    if form_url and (row.get("preview_failed") or st.session_state.get("assistance_required")):
        st.info("Open the company window to check what is missing. Only you can send the form.")
        if st.button("Open with my help", type="primary"):
            launch(directory, jobs, job, version, form_url=form_url)
            st.rerun()
        if not st.session_state.get("assistance_required") and st.button("Retry preview"):
            prepare(directory, jobs, job, form_url=form_url, expected_version=version)
            st.rerun()
    elif form_url:
        review_actions(directory, jobs, rows, job, row, uid, form_url, answering, revision)
    elif not job:
        st.caption("Use the company link above. You can record your application here afterwards.")
    st.caption("Already sent the form yourself? Record it here if it isn’t in Applications yet.")
    actions = st.columns(2)
    if actions[0].button("I applied manually", key="manual_" + uid):
        decision(directory, jobs, uid, version, "Applied manually", "Confirmed by you.")
        st.rerun()
    if actions[1].button("Skip", key="dismiss_" + uid):
        decision(directory, jobs, uid, version, "Skipped", "Dismissed by you.")
        st.rerun()


def review_actions(directory, jobs, rows, job, row, uid, form_url, answering, revision):
    version = row.get("version")
    update_needed = row.get("refreshed") or row.get("form_url") != form_url or not row.get("signature")
    if update_needed:
        attempted = st.session_state.setdefault("preview_attempts", {})
        token = (version, form_url, revision)
        if attempted.get(uid) == token:
            st.warning("Couldn't verify this preview. Your changes are saved. Try again or use the company website.")
            if not st.button("Retry preview", key="retry-" + uid):
                return
        with st.spinner("Updating your preview. Nothing will be sent."):
            result = prepare(directory, jobs, job, form_url=form_url, expected_version=version)
        attempted[uid] = (result["version"], form_url, revision)
        st.session_state.pop("editing_preview", None)
        st.rerun()
    limited = used_today(rows) >= 10
    if limited:
        st.warning("You’ve used all 10 applications for today. Come back tomorrow.")
    elif answering:
        st.caption("Save your answers above, or complete them yourself on the company website.")
    elif st.session_state.get("opened_form") == (uid, version):
        st.info("Check the browser window. Finish any missing details and click Submit there yourself.")
    else:
        st.info("Review your details above. Fill application opens a browser window for you to finish and submit.")

    if st.button("Fill application", key=f"fill-{uid}-{version}",
                 type="secondary" if answering else "primary", disabled=limited):
        launch(directory, jobs, job, version, form_url=form_url)
        st.session_state.opened_form = (uid, version)
        st.rerun()
    if (limited or row["status"] != READY or not row.get("signature")
            or st.session_state.get("opened_form") == (uid, version)):
        return
    with st.expander("Other option · Send through JobYukti"):
        st.warning("Use this only if you have not submitted on the company website.")
        confirmed = st.checkbox("I reviewed this application and want JobYukti to send it.",
                                key=f"send-confirm-{uid}-{version}")
        if st.button("Submit now", key=f"approve-{uid}-{version}", disabled=not confirmed) and confirmed:
            approve(directory, jobs, job, version)
            st.rerun()
