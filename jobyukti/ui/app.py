import logging
import sqlite3
import subprocess

import streamlit as st

from jobyukti.storage import DATA_DIR, initialize_storage
from jobyukti.ui.profile import render_profile
from jobyukti.ui.discovery import render_jobs, saved_jobs
from jobyukti.ui.home import navigation, home
from jobyukti.ui.tracker import tracker
from jobyukti.profile.store import read_profile
from jobyukti.ui.application_review import render_queue, worker, settings
from jobyukti.application_queue import auto_enabled

logging.basicConfig(level=logging.INFO)
st.set_page_config(page_title="JobYukti", layout="wide", initial_sidebar_state="expanded")

try:
    initialize_storage(DATA_DIR)
except (OSError, sqlite3.Error):
    logging.getLogger(__name__).exception("Could not initialize local storage")
    st.error("Local storage could not be opened. Check the terminal for details.")
else:
    try:
        if auto_enabled(DATA_DIR):
            worker(DATA_DIR)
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
    except (ValueError, OSError, sqlite3.Error, subprocess.SubprocessError) as exc:
        st.error(str(exc))
