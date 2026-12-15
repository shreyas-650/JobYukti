import logging
import os
import sqlite3

import streamlit as st

from jobyukti.storage import DATA_DIR, initialize_storage
from jobyukti.ui.profile import render_profile
from jobyukti.ui.discovery import render_jobs, saved_jobs
from jobyukti.ui.home import navigation, home
from jobyukti.ui.tracker import tracker
from jobyukti.profile.store import read_profile
from jobyukti.ui.application_review import render_queue, settings
from jobyukti.ui.wording import show_error, show_problem

os.environ["JOBYUKTI_EXTRACTOR"] = "rules"
logging.basicConfig(level=logging.INFO)
st.set_page_config(page_title="JobYukti", layout="wide", initial_sidebar_state="expanded")

try:
    initialize_storage(DATA_DIR)
except (OSError, sqlite3.Error) as exc:
    logging.getLogger(__name__).exception("Could not initialize local storage")
    show_error("JobYukti couldn’t open your saved files. Check access to the project folder.", exc)
else:
    try:
        page = navigation(DATA_DIR)
        if page == "Home":
            home(DATA_DIR)
        elif page == "Jobs":
            render_jobs(DATA_DIR)
        elif page == "Needs my help":
            render_queue(DATA_DIR)
        elif page == "Applications":
            tracker(DATA_DIR, saved_jobs(DATA_DIR), read_profile(DATA_DIR)[0])
        elif page == "Settings":
            settings(DATA_DIR)
        else:
            render_profile(DATA_DIR)
    except Exception as exc:
        logging.getLogger(__name__).warning("Page action stopped (%s)", type(exc).__name__)
        show_problem(exc if isinstance(exc, ValueError) else ValueError("Please check the current page and try again."))
