"""Local editor for candidate facts, preferences and screening answers."""

import base64
from copy import deepcopy
from datetime import date, datetime

import streamlit as st

from jobyukti.discovery.companies import COMPANIES
from jobyukti.discovery.store import read
from jobyukti.ui.finder import role_key, relevant, in_india
from jobyukti.matching.review import review, early_career
from jobyukti.matching.questions import answer_suggestion, canonical
from jobyukti.matching.form_answers import experience_answer, form_facts, needs_reconfirmation
from jobyukti.matching.criteria import question_key
from jobyukti.matching.engine import evaluate, job_requirements
from jobyukti.profile.model import CONTACT_FIELDS, FACTS, MAX_JSON, MAX_RESUME, PREFERENCES, decode, encode
from jobyukti.profile.store import backup_root, read_profile, save_profile


DETAIL_QUESTIONS = {
    **{field: field for field in CONTACT_FIELDS},
    "Previous engineering internship": "Have you completed an engineering, backend or AI internship?",
    "Years of work experience": "How many years of work experience do you have? (Enter a number, including 0.)",
    "Degree": "What degree are you studying for or have you completed?",
    "Institution": "Which institution do you attend?",
    "Branch": "What is your main subject or branch?",
    "Graduation year": "What year did you graduate, or when will you graduate?",
    "Skills": "What skills do you have?",
    "Experience": "What jobs or internships have you done?",
    "Availability": "When can you start work?",
    "Available internship duration": "How long can you work as an intern?",
    "Academic results": "What grades or marks have you received?",
    "Work authorization": "In which countries are you legally allowed to work?",
}

JOB_QUESTIONS = {
    "Preferred roles": "What jobs would you like?",
    "Locations": "Where would you like to work?",
    "Internship duration": "How long would you like your internship to be?",
    "Stipend / salary": "How much would you like to earn?",
    "Excluded employers": "Are there any companies you want to skip?",
}


def grouped_questions(jobs, matches):
    groups = {}
    for job, match in zip(jobs, matches):
        if match.status != "Needs review" or not (in_india(job) and relevant(job) and early_career(job)):
            continue
        for reason in match.reasons:
            if reason.startswith("Confirm requirement: "):
                clause = reason.removeprefix("Confirm requirement: ")
                group = groups.setdefault(canonical(clause), {"label": clause, "jobs": set(), "variants": set()})
                group["jobs"].add((job["employer"], job["title"]))
                group["variants"].add(clause)
    return sorted(groups.items(), key=lambda item: (-len(item[1]["jobs"]), item[0]))


def render_profile(data_dir):
    st.header("Profile")
    profile, revision = read_profile(data_dir)
    if notice := st.session_state.get("profile_notice"):
        st.success(notice)
    if st.button("Reload saved profile"):
        st.rerun()

    def save(updated, value="profile"):
        st.session_state.pop("profile_notice", None)
        save_profile(data_dir, updated, revision)
        saved, _ = read_profile(data_dir)
        if saved != updated:
            raise ValueError("Save could not be verified. Reload the saved profile before trying again.")
        now = datetime.now().astimezone().isoformat(timespec="seconds")
        st.session_state.profile_notice = f"Saved: {value} at {now}"
        st.rerun()

    updated = deepcopy(profile)
    facts, prefs, answers, attachment, transfer = st.tabs(
        ["About me", "Jobs I want", "Application questions", "My resume", "Backups"])
    with facts:
        verified = form_facts(profile)
        stale = [k for k, f in profile["facts"].items() if needs_reconfirmation(k, f)]
        if stale:
            st.warning("Please reconfirm these experience answers. JobYukti checks them every 90 days.")
            for key in stale:
                st.text(DETAIL_QUESTIONS.get(key, key) + " · " + profile["facts"][key]["value"])
            st.caption("Use the experience form below or open Application questions to review saved answers.")
        pending = [name for name in CONTACT_FIELDS if name not in verified and name in profile["facts"]]
        with st.expander("Contact details for applications", expanded=bool(pending)):
            st.caption("Check each value. Only confirmed details can fill employer forms. Leave unused fields blank.")
            with st.form(f"contacts-{revision}", enter_to_submit=False):
                inputs = {}
                for name in CONTACT_FIELDS:
                    old = profile["facts"].get(name, {}).get("value", "")
                    state = "Confirmed" if name in verified else "Awaiting confirmation" if old else "Empty"
                    inputs[name] = st.text_input(name, old, help=state).strip()
                if st.form_submit_button("Confirm and save contact details"):
                    contacts = deepcopy(profile)
                    for name, value in inputs.items():
                        if not value or value == verified.get(name):
                            continue
                        previous = profile["facts"].get(name, {})
                        source = previous["source"] if previous.get("value") == value else "Entered in About me"
                        contacts["facts"][name] = dict(value=value, source=source,
                                                       confirmed_on=date.today().isoformat(), expires_on=None)
                    save(contacts, "contact details")
        jobs = [job for board in [c.board for c in COMPANIES if c.board] + ["manual"]
                for job in read(data_dir, board)["jobs"].values() if job["status"] != "Closed"]
        reviews = [review(job, profile, data_dir) for job in jobs]
        matches = [match for match, _ in reviews]
        with st.expander("Job match summary"):
            st.metric("Likely fits", len({role_key(j) for j, m in zip(jobs, matches) if m.status == "Eligible"}))
        questions = {k: k.removeprefix("Requirement: ") for k in profile["facts"] if k.startswith("Requirement: ")}
        st.caption("Confirm your details so JobYukti can use them to match you with jobs.")
        groups = grouped_questions(jobs, matches)
        suggestions, manual = [], []
        for key, group in groups:
            suggested, missing, sources = answer_suggestion(group["label"], verified)
            (suggestions if suggested else manual).append((key, group, missing, sources, suggested))

        def question_form(rows, suggested):
            with st.form(f"shared-{suggested}-{revision}"):
                edits = {}
                for key, group, missing, sources, proposal in rows:
                    st.caption(" · ".join(f"{company} — {title}" for company, title in sorted(group["jobs"])))
                    edits[key] = st.selectbox(group["label"], ["Skip", "Yes", "No"],
                                              index=["Skip", "Yes", "No"].index(proposal or "Skip"), key="shared-" + key)
                    for variant in sorted(group["variants"] - {group["label"]}):
                        st.caption(variant)
                    for source in sources:
                        st.caption("From your confirmed answer: " + source)
                    if missing and (sources or any(word in group["label"].lower() for word in ("javascript", "apis", "dsa", "python", "skills"))):
                        st.caption("Still to confirm: " + ", ".join(missing))
                if st.form_submit_button("Confirm all suggested" if suggested else "Save selected answers"):
                    for key, group, *_ in rows:
                        answer = edits[key]
                        if answer != "Skip":
                            for variant in group["variants"]:
                                updated["facts"][question_key(variant)] = dict(value=answer, source="Confirmed in About me",
                                    confirmed_on=date.today().isoformat(), expires_on=None)
                    save(updated, "selected requirement answers")

        if suggestions:
            st.subheader(f"Skill suggestions ({len(suggestions)})")
            question_form(suggestions, True)
        if manual:
            with st.expander(f"Review remaining questions ({len(manual)})"):
                question_form(manual, False)
        if profile["facts"]:
            with st.expander("Saved details and confirmation dates"):
                st.table([{"Question": DETAIL_QUESTIONS.get(name, questions.get(name, name)), "Your answer": fact["value"], "How you know": fact["source"],
                           "Confirmed on": fact["confirmed_on"] or "Unconfirmed",
                           "Expires on": fact["expires_on"] or "—",
                           "Available for matching": name in verified}
                          for name, fact in profile["facts"].items()])
        # Keep both answers in one stable form. Switching the old question selector
        # discarded the previous form's unsent browser inputs.
        with st.form(f"experience-details-{revision}"):
            fields = ("Years of work experience", "Previous engineering internship")
            previous = [profile["facts"].get(key, {}).get("value", "") for key in fields]
            years = st.text_input("Total years of work experience (0 is a valid answer)", previous[0])
            choices = ["", "Yes", "No"]
            internship = st.selectbox(DETAIL_QUESTIONS[fields[1]], choices,
                                      index=choices.index(previous[1]) if previous[1] in choices else 0)
            if st.form_submit_button("Confirm and save experience answers"):
                import re
                if years.strip() and not re.fullmatch(r"\d+(?:\.\d+)?", years.strip()):
                    raise ValueError("Enter a nonnegative number of years.")
                for key, value in zip(fields, [years.strip(), internship]):
                    if value:
                        updated["facts"][key] = dict(value=value, source="Self-reported",
                                                      confirmed_on=date.today().isoformat(), expires_on=None)
                if not years.strip() and not internship:
                    raise ValueError("Enter an experience answer before saving.")
                save(updated, ", ".join(v for v in (years.strip(), internship) if v))
        field = st.selectbox("Choose a question", [k for k in FACTS if k not in fields], format_func=DETAIL_QUESTIONS.__getitem__)
        label = DETAIL_QUESTIONS[field]
        if jobs and st.checkbox("Answer a requirement from a saved job", key="review_saved_requirements"):
            saved = profile["facts"]
            choices = []
            for job, (match, items) in zip(jobs, reviews):
                pending = [r.removeprefix("Confirm requirement: ") for r in match.reasons if r.startswith("Confirm requirement: ")]
                answered = [c for c in job_requirements(job, [i["text"] for i in items if i["mandatory"]]) if question_key(c) in saved]
                choices.append({question_key(c): c for c in pending + answered})
            options = [i for i, group in enumerate(choices) if group]
            if options:
                index = st.selectbox("Choose a job to review", options, format_func=lambda i:
                                     f"{jobs[i]['title']} - {jobs[i]['employer']} - {jobs[i]['location']}")
                questions = choices[index]
                field = st.selectbox("Which requirement can you confirm?", sorted(questions), format_func=questions.get)
                label = "Do you meet this whole requirement?"
        fact = profile["facts"].get(field, {})
        with st.form(f"fact-{field}-{revision}"):
            if field.startswith("Requirement: ") or field == "Previous engineering internship":
                options = ["", "Yes", "No"]
                value = st.selectbox(label, options, index=options.index(fact["value"]) if fact.get("value") in options else 0)
            else:
                value = st.text_area(label, fact.get("value", ""), help="Leave this blank and save to remove this detail.")
            source = st.text_input("How do you know this?", fact.get("source", "From memory"),
                                   help="For example, from memory or from your degree certificate.")
            expiry = st.date_input("Valid until (optional)", value=fact.get("expires_on"))
            confirm = st.checkbox("I confirm these details are correct.")
            if st.form_submit_button("Save detail"):
                if field.startswith("Requirement: ") and (not value or not confirm):
                    raise ValueError("Choose Yes or No and confirm the answer before saving.")
                if value.strip():
                    updated["facts"][field] = {"value": value.strip(), "source": source.strip(),
                                               "confirmed_on": date.today().isoformat() if confirm else None,
                                               "expires_on": expiry.isoformat() if expiry else None}
                else:
                    updated["facts"].pop(field, None)
                save(updated, value.strip() or "detail removed")

    with prefs, st.form(f"preferences-{revision}"):
        for name in PREFERENCES:
            value = st.text_area(JOB_QUESTIONS[name], profile["preferences"].get(name, ""))
            if value.strip():
                updated["preferences"][name] = value.strip()
            else:
                updated["preferences"].pop(name, None)
        if st.form_submit_button("Save job choices"):
            save(updated)

    with answers:
        choices = {k: v for k, v in profile["facts"].items() if k.startswith("Choice: ")}
        if choices:
            with st.expander("Saved selections"):
                for key, choice in choices.items():
                    st.write(key.removeprefix("Choice: "))
                    st.text(choice["value"])
                    if st.button("Clear selection and ask again", key="forget-" + key):
                        changed = deepcopy(profile)
                        del changed["facts"][key]
                        save(changed, "selection removed")
        for key, fact in profile["facts"].items():
            if key.startswith(("Choice: ", "Form: ")) and needs_reconfirmation(key, fact):
                st.text(key.split(": ", 1)[1] + " · " + fact["value"])
                if st.button("Confirm this is still correct", key="reconfirm-" + key):
                    changed = deepcopy(profile)
                    changed["facts"][key].update(confirmed_on=date.today().isoformat(), expires_on=None)
                    save(changed, "experience confirmed")
        existing = st.selectbox("Choose an application question", [None, *profile["answers"]],
                                format_func=lambda q: q or "Add a question")
        if existing and experience_answer("Form: " + existing) and "Form: " + existing not in verified:
            st.info("Check this experience answer and confirm it before using it on applications.")
        with st.form(f"answers-{existing}-{revision}"):
            question = existing or st.text_input("New question").strip()
            answer = st.text_area("Your answer", profile["answers"].get(existing, ""),
                                  help="Clear the answer to remove a saved question.")
            approved = st.checkbox("I confirm this exact answer for application forms.")
            if st.form_submit_button("Save answer"):
                if not question:
                    raise ValueError("Enter a screening question.")
                if existing is None and question in profile["answers"]:
                    raise ValueError("Select the existing question to edit its answer.")
                updated = deepcopy(profile)
                form_key = "Form: " + question
                updated["facts"].pop(form_key, None)
                if approved and answer.strip():
                    updated["facts"][form_key] = dict(value=answer.strip(), source="Application questions",
                        confirmed_on=date.today().isoformat(), expires_on=None)
                if answer.strip():
                    updated["answers"][question] = answer.strip()
                else:
                    updated["answers"].pop(question, None)
                save(updated, answer.strip() or "answer removed")

    with attachment:
        if resume := profile["resume"]:
            st.download_button("Download attached resume", base64.b64decode(resume["content"]),
                               file_name="resume." + resume["format"])
            if st.button("Remove resume"):
                save({**profile, "resume": None})
        upload = st.file_uploader("Local resume (up to 5 MiB)", type=["pdf", "docx"], key=f"resume-{revision}")
        if st.button("Attach resume", disabled=upload is None):
            if upload.size > MAX_RESUME:
                raise ValueError("Resume exceeds 5 MiB.")
            save({**profile, "resume": {"format": upload.name.rsplit(".", 1)[-1].lower(),
                                        "content": base64.b64encode(upload.getvalue()).decode("ascii")}})

    with transfer:
        st.download_button("Export profile and answers (JSON)", encode(profile),
                           file_name="jobyukti-profile.json", mime="application/json")
        st.caption("Exports include all saved details, preferences, answers and the attached resume. "
                   "Use encrypted storage for any copy taken off this device.")
        upload = st.file_uploader("Import profile JSON", type=["json"], key=f"import-{revision}")
        replace = st.checkbox("I trust the recorded confirmations and want to replace my saved profile.",
                              key=f"replace-{revision}")
        if st.button("Import profile", disabled=upload is None or not replace):
            if upload.size > MAX_JSON:
                raise ValueError("Profile exceeds 8 MiB.")
            save(decode(upload.getvalue()))
        st.caption(f"Automatic local backups: {backup_root(data_dir)}")
