"""Local editor for candidate facts, preferences and screening answers."""

import base64
import re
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
from jobyukti.profile.model import CONTACT_FIELDS, FACTS, MAX_JSON, MAX_RESUME, PREFERENCES, WORK_FIELDS, decode, encode
from jobyukti.profile.store import backup_root, read_profile, save_profile
from jobyukti.privacy import private_profile
from jobyukti.profile.model import EMPLOYMENT_FIELDS, PAY_FIELDS, PAY_PERIODS, PAY_ROLES, PAY_TYPES


DETAIL_QUESTIONS = {
    **{field: field for field in CONTACT_FIELDS},
    **{field: field for field in WORK_FIELDS},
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


def work_preferences(profile, revision, save):
    facts = profile["facts"]
    verified = form_facts(profile)
    suggestions = {}
    for question, field, value in [
        ("available for a six-month internship", "Available internship duration", "6 months"),
        ("start date: immediate / as soon as possible", "Availability", "Immediately"),
        ("available to work full-time", "Available to work full-time", None),
    ]:
        answer = verified.get("Requirement: " + question)
        if field not in facts and (answer == "Yes" or (value is None and answer == "No")):
            suggestions[field] = (value or answer, question)
    with st.expander("Work preferences and availability", expanded=not any(k in facts for k in WORK_FIELDS)):
        st.caption("These apply to matching questions only. Choosing a city does not promise relocation or office attendance.")
        with st.form(f"work-{revision}", enter_to_submit=False):
            edits = {}
            for field in WORK_FIELDS:
                current = verified.get(field, "")
                if field in facts and not current:
                    st.caption(f"Please check your previous answer for {field}: {facts[field]['value']}")
                if field in ("Willing to relocate", "Available to work full-time"):
                    values = ["Yes", "No"]
                    value = st.selectbox(field + "?", values, index=values.index(current) if current in values else None)
                elif field == "Preferred work types":
                    values = ["Remote", "Hybrid", "Office"]
                    value = ", ".join(st.multiselect(field, values, default=[v for v in current.split(", ") if v in values]))
                elif field == "Preferred work locations":
                    value = st.text_input("Preferred work locations", current, placeholder="Separate cities with commas").strip()
                elif field == "Availability":
                    value = st.text_input("Earliest joining date", current, placeholder="YYYY-MM-DD or Immediately").strip()
                else:
                    value = st.text_input("Internship duration in months", re.sub(r" months?$", "", current)).strip()
                if field in suggestions:
                    suggestion, reason = suggestions[field]
                    if st.checkbox(f"Use {suggestion} · You confirmed “{reason}”", key=f"work-suggestion-{field}-{revision}"):
                        value = value or suggestion
                if value:
                    edits[field] = value
            st.caption("Blank fields stay unchanged. Please confirm availability again after 90 days or once the joining date has passed.")
            if st.form_submit_button("Confirm and save work details"):
                changed = deepcopy(profile)
                for field, value in edits.items():
                    if field == "Availability":
                        if value.lower() == "immediately":
                            value = "Immediately"
                        else:
                            try:
                                start = date.fromisoformat(value)
                            except ValueError:
                                raise ValueError("Enter your joining date as YYYY-MM-DD or type Immediately.") from None
                            if start < date.today():
                                raise ValueError("Choose today or a future joining date.")
                            value = start.isoformat()
                    if field == "Available internship duration":
                        months = re.fullmatch(r"([1-9]\d?)(?: months?)?", value, re.I)
                        if not months:
                            raise ValueError("Enter the number of months you can commit to.")
                        value = months[1] + (" month" if months[1] == "1" else " months")
                    if field == "Preferred work locations":
                        value = ", ".join(dict.fromkeys(v.strip() for v in value.split(",") if v.strip()))
                        if not value:
                            raise ValueError("Enter at least one city.")
                    if value != verified.get(field):
                        changed["facts"][field] = dict(value=value, source="Work preferences and availability",
                            confirmed_on=date.today().isoformat(), expires_on=None)
                if not edits:
                    st.warning("Enter an answer or choose a suggestion first.")
                else:
                    save(changed, "work details")


def employment_details(profile, revision, save):
    facts = profile["facts"]
    fields = EMPLOYMENT_FIELDS + PAY_FIELDS
    stale = {k for k in fields if k in facts and needs_reconfirmation(k, facts[k])}
    with st.expander("Employment and pay", expanded=bool(stale)):
        st.caption("Leave anything you don't want to share blank. Check changing details every 90 days.")
        with st.form(f"employment-{revision}", enter_to_submit=False):
            def choose(label, options, old):
                return st.selectbox(label, options, index=options.index(old) if old in options else None)

            edits, remove, renew = {}, set(), set()
            for field in fields:
                old = facts.get(field, {})
                value = old.get("value", "")
                if field == "Employment status":
                    edits[field] = dict(value=choose(field, ("Employed", "Not employed", "Self-employed",
                                                             "Intern", "Student", "Not applicable"), value))
                elif field in PAY_FIELDS:
                    st.markdown(f"**{field} (optional)**")
                    st.caption("Used only when the type of pay, role, currency and time period match.")
                    left, right = st.columns(2)
                    with left:
                        amount = st.text_input(field + " amount", value, placeholder="Numbers only").strip()
                        role = choose(field + " role type", PAY_ROLES, old.get("role"))
                        basis = choose(field + " type", PAY_TYPES, old.get("basis"))
                    with right:
                        currency = st.text_input(field + " currency", old.get("currency", ""),
                                                 placeholder="INR, USD, EUR…", max_chars=3).strip().upper()
                        period = choose(field + " period", PAY_PERIODS, old.get("period"))
                    edits[field] = dict(value=amount, role=role, basis=basis, currency=currency, period=period)
                else:
                    hint = "Days, e.g. 30, or Not applicable" if field == "Notice period" else "Leave blank to skip"
                    text = st.text_input(field, value, placeholder=hint).strip()
                    if field == "Notice period" and text.isascii() and text.isdigit():
                        text += " days"
                    edits[field] = dict(value=text)
                if field in stale and st.checkbox(f"Confirm {field.lower()} again"):
                    renew.add(field)
                if old and st.checkbox(f"Remove {field.lower()}"):
                    remove.add(field)
            confirm = st.checkbox("I confirm the employment and pay details I changed.")
            if st.form_submit_button("Save employment details"):
                if not confirm:
                    st.warning("Confirm your changes before saving.")
                    return
                updated = deepcopy(profile)
                for key, edit in edits.items():
                    if key in remove:
                        updated["facts"].pop(key, None)
                        continue
                    if not any(edit.values()):
                        continue
                    if not all(edit.values()):
                        st.warning(f"Complete {key.lower()} or clear all its fields.")
                        return
                    if key == "Notice period" and not re.fullmatch(r"\d+\s+days?|not applicable", edit["value"], re.I):
                        st.warning("Enter your notice period in days or type Not applicable.")
                        return
                    if key in PAY_FIELDS and (not re.fullmatch(r"[0-9]+(?:\.[0-9]{1,2})?", edit["value"])
                                              or not re.fullmatch(r"[A-Z]{3}", edit["currency"])):
                        st.warning("Use a number for pay and a three-letter currency code, such as INR.")
                        return
                    if key in renew or any(facts.get(key, {}).get(k) != v for k, v in edit.items()):
                        updated["facts"][key] = dict(**edit, source="Employment and pay",
                                                     confirmed_on=date.today().isoformat(), expires_on=None)
                if updated == profile:
                    st.info("No changes to save. Use Remove to clear a saved detail.")
                    return
                save(updated, "employment details")


def render_profile(data_dir):
    st.header("Profile")
    profile, revision = read_profile(data_dir)
    if private_profile(profile):
        st.warning("An older profile contains a private question. Saving and exporting are paused. "
                   "The original file is unchanged. Check it before continuing.")
        return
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
        work_preferences(profile, revision, save)
        employment_details(profile, revision, save)
        stale = [k for k, f in profile["facts"].items() if needs_reconfirmation(k, f)]
        if stale:
            st.warning("Please check these answers before using them again.")
            for key in stale:
                st.text(DETAIL_QUESTIONS.get(key, key) + " · " + profile["facts"][key]["value"])
            st.caption("Update work details above or check your saved answers below.")
        pending = [name for name in CONTACT_FIELDS if name not in verified and name in profile["facts"]]
        with st.expander("Contact details for applications", expanded=bool(pending)):
            st.caption("Check each value. Only confirmed details can fill employer forms. Leave unused fields blank.")
            with st.form(f"contacts-{revision}", enter_to_submit=False):
                inputs = {}
                for name in CONTACT_FIELDS:
                    old = profile["facts"].get(name, {}).get("value", "")
                    state = "Confirmed" if name in verified else "Awaiting confirmation" if old else "Empty"
                    inputs[name] = st.text_input(name, old, help=state).strip()
                if st.form_submit_button("Save details"):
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
                           "Confirmed on": fact.get("confirmed_on") or "Unconfirmed",
                           "Expires on": fact.get("expires_on") or "—",
                           "Can fill forms": name in verified}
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
                if years.strip() and not re.fullmatch(r"\d+(?:\.\d+)?", years.strip()):
                    raise ValueError("Enter a nonnegative number of years.")
                for key, value in zip(fields, [years.strip(), internship]):
                    if value:
                        updated["facts"][key] = dict(value=value, source="Self-reported",
                                                      confirmed_on=date.today().isoformat(), expires_on=None)
                if not years.strip() and not internship:
                    raise ValueError("Enter an experience answer before saving.")
                save(updated, ", ".join(v for v in (years.strip(), internship) if v))
        field = st.selectbox("Choose a question", [k for k in FACTS if k not in fields + WORK_FIELDS + EMPLOYMENT_FIELDS + PAY_FIELDS], format_func=DETAIL_QUESTIONS.__getitem__)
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
            source = st.text_input("Where did this information come from?", fact.get("source", "From memory"),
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
        st.caption("Enter passwords, verification codes and assessment answers only on the company website.")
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
                    save(changed, "answer confirmed")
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
        st.download_button("Download a profile backup", encode(profile),
                           file_name="jobyukti-profile.json", mime="application/json")
        st.caption("Exports include all saved details, preferences, answers and the attached resume. "
                   "Use encrypted storage for any copy taken off this device.")
        upload = st.file_uploader("Choose a profile backup", type=["json"], key=f"import-{revision}")
        replace = st.checkbox("I trust the recorded confirmations and want to replace my saved profile.",
                              key=f"replace-{revision}")
        if st.button("Import profile", disabled=upload is None or not replace):
            if upload.size > MAX_JSON:
                raise ValueError("Profile exceeds 8 MiB.")
            save(decode(upload.getvalue()))
        with st.expander("Where backups are saved"):
            st.text(str(backup_root(data_dir)))
