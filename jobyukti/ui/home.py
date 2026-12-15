"""Navigation and daily overview."""
from datetime import date

import streamlit as st
from jobyukti import assistance_state as sessions

from jobyukti.application_queue import INPUT, READY, UNCLEAR, summary
from jobyukti.profile.model import confirmed_facts
from jobyukti.profile.store import read_profile
from jobyukti.ui.discovery import saved_jobs
from jobyukti.ui.tracker import needs_confirmation, records
from jobyukti.ui.wording import display_name

PAGES = {"Home": "home", "Jobs": "work_outline", "Needs my help": "inbox",
         "Applications": "assignment", "Profile": "person", "Settings": "settings"}


def go(page, uid=None):
    st.session_state.section = page
    if uid:
        st.session_state.review_selection = uid


def navigation(directory):
    st.markdown("""<style>
    .stMainBlockContainer {max-width:1080px;padding-top:3.6rem;padding-bottom:4rem}
    [data-testid="stSidebar"] {background:#132e3b;color:#f5fcfc}
    [data-testid="stSidebar"] h1 {color:#fff;font-size:1.65rem;letter-spacing:-1px;margin-bottom:1.4rem}
    [data-testid="stSidebar"] button {color:#e2eff1;background:transparent;border:0;
        justify-content:flex-start;padding:.78rem 1rem;border-radius:10px}
    [data-testid="stSidebar"] button:hover {background:#214554;color:white}
    [data-testid="stSidebar"] button[kind="primary"] {background:#235352;color:#b7ffea}
    [data-testid="stSidebar"] button > div {justify-content:flex-start;width:100%}
    [data-testid="stSidebar"] [data-testid="stVerticalBlock"] {gap:.45rem}
    [data-testid="stSidebar"] hr {border-color:#37525c}
    [data-testid="stSidebar"] [data-testid="stCaptionContainer"] {color:#d7e4eb}
    [data-testid="stMetric"],[data-testid="stExpander"],[data-testid="stForm"],
    [data-testid="stVerticalBlockBorderWrapper"] {background:white;border-radius:14px}
    [data-testid="stMetric"] {padding:1.15rem;border:1px solid #dde5eb}
    [data-testid="stMetricValue"] {font-weight:650;color:#076b61}
    .stMain h2 {font-size:2rem;letter-spacing:-.8px}
    .stMain h3 {font-size:1.18rem}
    .stMain button {border-radius:9px}
    .stMain [data-testid="stHorizontalBlock"] {align-items:center}
    </style>""", unsafe_allow_html=True)
    selected = st.session_state.setdefault("section", "Home")
    with st.sidebar:
        st.title("JobYukti")
        for name, icon in PAGES.items():
            st.button(name, icon=f":material/{icon}:", type="primary" if name == selected else "secondary",
                      use_container_width=True, on_click=go, args=(name,))
        st.divider()
        st.caption("Auto-submit is off")
        if sessions.paused(directory):
            st.warning("All applications are paused.")
            if st.button("Allow Continue"):
                sessions.pause_all(directory, False)
                st.rerun()
            st.caption("Each open form waits until you click Continue.")
        elif st.button("Pause all"):
            sessions.pause_all(directory)
            st.rerun()
    return selected


def home(directory):
    rows = records(directory, saved_jobs(directory))
    name = confirmed_facts(read_profile(directory)[0]).get("First name")
    st.caption(date.today().strftime("%A, %d %B %Y"))
    st.header(f"Welcome back, {name}" if name else "Your job search")
    pending = [(uid, r) for uid, r in rows.items() if r["status"] in {INPUT, READY, "Failed"} or needs_confirmation(r)]
    pending.sort(key=lambda pair: pair[1]["status"] == UNCLEAR)
    counts = summary(rows)
    left, middle, right = st.columns(3)
    left.metric("Applied today", counts["Applied"])
    middle.metric("Waiting for you", len(pending))
    right.metric("Total applied", sum(r["status"] in {"Applied", "Applied manually"} for r in rows.values()))
    st.space("small")
    heading, action = st.columns([3, 1])
    heading.subheader("Next steps")
    action.button("Browse jobs", type="primary", icon=":material/search:", on_click=go, args=("Jobs",))
    if not pending:
        st.success("You're all caught up.")
    for uid, row in pending[:5]:
        with st.container(border=True, gap="small"):
            details, status, button = st.columns([4, 2, 1])
            details.markdown(f"**{row['company']}**  \n{row['role']}")
            if needs_confirmation(row):
                status.badge("Did you apply?", color="orange")
            else:
                label = display_name(row["status"])
                status.badge(label, color="green")
            button.button("Open", key="open_" + uid, on_click=go, args=("Needs my help", uid))
    if len(pending) > 5:
        st.button("See all pending applications", on_click=go, args=("Needs my help",))
    with st.expander("Today's activity"):
        st.write("  ·  ".join(f"{display_name(label)} ({count})" for label, count in counts.items()))
