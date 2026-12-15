"""Search published openings, check source health and save official job links."""

from difflib import SequenceMatcher

import streamlit as st

from jobyukti.discovery.companies import COMPANIES
from jobyukti.discovery.store import read, refresh, save_manual, search


from jobyukti.ui.finder import ranked_jobs, role_key
from jobyukti.ui.tracker import application_form, ask_outcome, key, locked, needs_confirmation, records
from jobyukti.matching.review import HINTS
from jobyukti.profile.store import read_profile
from jobyukti.application_queue import prepare
from jobyukti.ui.website import website_controls
from jobyukti import assistance_state as sessions
from jobyukti.ui.wording import display_name


def saved_jobs(data_dir):
    return [dict(job, _key=f"{board}/{posting}") for board in [c.board for c in COMPANIES if c.board] + ["manual"]
            for posting, job in read(data_dir, board)["jobs"].items()]


def render_jobs(data_dir):
    st.header("Jobs")
    listings, manual, companies = st.tabs(["Job search", "Save a job link", "Companies"])
    boards = [company for company in COMPANIES if company.board]
    with listings:
        if st.button("Refresh jobs"):
            with st.spinner("Checking company job boards..."):
                for company in boards:
                    refresh(data_dir, company)
        states = {c.name: read(data_dir, c.board) for c in boards}
        with st.expander("Job board updates"):
            for name, state in states.items():
                if state["error"]:
                    st.warning(f"Couldn’t update {name}. You can still see saved jobs.")
            if any(s["error"] for s in states.values()):
                with st.expander("Show error details"):
                    for name, state in states.items():
                        if state["error"]:
                            st.text(f'{name} · {state["error"]}')
            latest = max((s["last_success"] or "" for s in states.values()), default="")
            st.caption(f"Last successful refresh: {latest or 'No refresh yet'}")
        jobs = [dict(job, _key=f"{c.board}/{key}") for c in boards
                for key, job in states[c.name]["jobs"].items()]
        jobs.extend(dict(job, _key=f"manual/{key}") for key, job in read(data_dir, "manual")["jobs"].items())
        query = st.text_input("Search by job, skill, company or city", placeholder="e.g. intern Bengaluru")
        results = search(jobs, query)
        with st.expander("Filters"):
            if not st.checkbox("Include closed jobs"):
                results = [job for job in results if job["status"] != "Closed"]
            results = ranked_jobs(data_dir, results)
        st.write(f"{len({role_key(job) for job in results})} jobs")
        if results:
            by_key = {job["_key"]: job for job in results}
            labels = {uid: " · ".join(filter(None, (j["employer"], j["title"], j["location"])))
                      for uid, j in by_key.items()}
            for uid, label in list(labels.items()):
                if list(labels.values()).count(label) > 1:
                    labels[uid] = label + " · " + uid.split("/")[-1]
            selected = st.selectbox("Choose a job", list(by_key), format_func=labels.__getitem__)
            job = by_key[selected]
            st.subheader(job["title"])
            st.write(" · ".join(filter(None, (job["employer"], job["location"], job["type"], display_name(job["status"])))))
            with st.expander("Posting details"):
                st.caption(f'{job["_match"].score} points · Posting {job["posting_id"]}')
                st.caption(f'Posted: {job["posted"] or "Unknown"} | Last checked: {job["last_checked"]}')
            tracked = records(data_dir, jobs).get(key(job), {})
            st.link_button("Open company website", job["url"])
            if needs_confirmation(tracked):
                ask_outcome(data_dir, jobs, key(job), tracked)
            elif sessions.paused(data_dir):
                st.info("Applications are paused. Click Allow Continue in the sidebar when you're ready.")
            elif sessions.status(data_dir, key(job)) and not locked(tracked) and tracked.get("status") != "Skipped":
                if st.button("Review application", type="primary"):
                    st.session_state.section = "Needs my help"
                    st.session_state.review_selection = key(job)
                    st.rerun()
            elif not locked(tracked) and tracked.get("status") != "Skipped":
                form_url = website_controls(job, applying=True)
                if form_url:
                    with st.spinner("Reading the employer form and filling confirmed answers…"):
                        preview = prepare(data_dir, jobs, job, form_url=form_url,
                                          expected_version=tracked.get("version"))
                    st.session_state.setdefault("preview_attempts", {})[key(job)] = (
                        preview["version"], form_url, preview["revision"])
                    st.session_state.section = "Needs my help"
                    st.session_state.review_selection = key(job)
                    st.rerun()
            application_form(data_dir, jobs, job, read_profile(data_dir)[0])
            similar = [other for other in jobs if other["_key"] != job["_key"] and other["employer"] == job["employer"]
                       and (other["location"] or "").casefold() == (job["location"] or "").casefold()
                       and SequenceMatcher(None, other["title"].casefold(), job["title"].casefold()).ratio() >= 0.88]
            if similar:
                st.caption("Similar postings at this company: " + ", ".join(j["title"] for j in similar))
            if job["source"] != "Manual" and st.button("Check if this job is still open"):
                company = next(c for c in boards if c.name == job["employer"])
                state = refresh(data_dir, company)
                current = state["jobs"].get(job["posting_id"], {})
                if state["error"] or current.get("status") != "Open":
                    st.warning("Could not confirm that this job is open.")
                else:
                    st.link_button("Open verified posting", current["url"])


    with manual, st.form("manual-job"):
        employer = st.text_input("Company name")
        title = st.text_input("Job title")
        url = st.text_input("Official job link")
        location = st.text_input("City or remote (optional)")
        job_type = st.text_input("Job type (optional)")
        description = st.text_area("Job description (optional)")
        posting_id = st.text_input("Posting ID (optional)")
        requisition = st.text_input("Requisition ID (optional)")
        posted = st.date_input("Date posted (optional)", value=None)
        checked = st.checkbox("I checked this job on the company's official careers page.")
        if st.form_submit_button("Save job link"):
            if not checked:
                st.error("Check the official posting before saving.")
            elif any(employer.strip().casefold() == c.name.casefold() for c in boards):
                st.error("Use Refresh jobs for this connected company.")
            else:
                save_manual(data_dir, employer, title, url, location=location, job_type=job_type,
                            description=description, posting_id=posting_id, requisition_id=requisition,
                            posted=posted.isoformat() if posted else None)
                st.session_state.job_notice = "Job link saved."
                st.rerun()
    if notice := st.session_state.pop("job_notice", None):
        st.success(notice)
    with companies:
        rows = []
        for c in COMPANIES:
            state = states.get(c.name, {})
            rows.append({"Company": c.name, "Website": "https://" + c.website, "Careers page": c.careers,
                         "Hiring platform": c.ats, "How to find jobs": "Public feed" if c.board else "Manual link",
                         "Last successful check": state.get("last_success"),
                         "Status": "Could not update" if state.get("error") else ("Ready" if state.get("last_success") else
                                   ("Refresh to load jobs" if c.board else "Manual"))})
        st.dataframe(rows, hide_index=True, column_config={
            "Website": st.column_config.LinkColumn(), "Careers page": st.column_config.LinkColumn()})
