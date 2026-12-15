"""Visible names for existing saved values. Keep the file format unchanged."""
import re

import streamlit as st


def display_text(value):
    """Standardize employer wording for display without changing saved answer keys."""
    return re.sub(r"\br[eé]sum[eé]\b", "resume", value, flags=re.I)


def display_name(value):
    return {
        "Needs my input": "Answer questions",
        "Ready to review": "Review application",
        "Unclear - check manually": "Did you apply?",
        "Unclear": "Did you apply?",
        "Check requirements": "May be suitable",
        "Needs recheck": "Check if still open",
        "Failed": "Needs attention",
    }.get(value, value)


def show_error(message, detail):
    st.error(message)
    with st.expander("Show error details"):
        st.text(display_text(str(detail)))


def show_problem(exc):
    text = display_text(str(exc))
    if isinstance(exc, ValueError) and text.startswith((
        "Enter ", "Choose ", "Check ", "Please ", "This application", "This profile",
        "This job", "This choice", "Review ", "Select ", "Save could", "Undo ", "Resume exceeds",
        "Profile exceeds", "Daily limit", "An application", "Your ", "Prepare ")):
        st.error(text.replace("Prepare again", "Reopen this application"))
    else:
        show_error("We couldn’t finish this step. Check your details and try again.", exc)
