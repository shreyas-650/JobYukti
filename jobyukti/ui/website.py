"""One read-only form check shared by Jobs and Needs my help."""
from time import monotonic

import streamlit as st

from jobyukti.website import CLOSED, check_website


def website_controls(job, *, applying=False, primary=True):
    if not applying:
        st.session_state.assistance_required = False
    identity = tuple(job.get(k) for k in ("_key", "employer", "title", "url", "source",
                                          "posting_id", "status", "last_checked"))
    cache = st.session_state.setdefault("website_checks", {})
    checked, result = cache.get(identity, (0, None))
    if job["status"] == "Closed":
        result = CLOSED
    elif not result or monotonic() - checked > 300:
        result = None
    # In Jobs, Apply is a request for a preview, never an approval. Results
    # cached by other views must not start a preview on a rerun.
    preview = applying and (not result or bool(result.url))
    if preview:
        st.caption("Apply checks the website and prepares a preview. You decide when to send it.")
    label = "Apply" if preview else "Check again" if result else "Check website"
    automatic = not applying and result is None
    if automatic or (result != CLOSED and (applying or not result.url) and st.button(
            label, key="website-" + job["_key"],
            type="primary" if primary and (preview or result.status == "Could not check") else "secondary")):
        with st.spinner("Checking whether JobYukti can read this job's form…"):
            result = check_website(job)
        cache[identity] = (monotonic(), result)
        if preview and result.url:
            return result.url
        if not automatic:
            st.rerun()
        if not result.url and result != CLOSED:
            st.rerun()  # Display the retry button without repeating the request.
    if result:
        if not result.url:
            st.write(f"**{result.status}** · {result.message}")
        if getattr(result, "assisted_url", ""):
            if applying:
                if st.button("Open with my help", type="primary"):
                    return result.assisted_url
            else:
                st.session_state.assistance_required = True
                return result.assisted_url
        if not applying:
            return result.url
    elif not applying:
        st.caption("Check the website to see if JobYukti can fill this form.")
    return ""
