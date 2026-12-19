import streamlit as st

from components.assistant import render_assistant
from components.dashboard import render_dashboard
from components.decision_review import render_decision_review
from components.journal import render_journal
from components.memory_centre import render_memory_centre
from components.theme import (
    apply_royal_heritage_theme,
    render_sidebar_branding,
    render_sidebar_creed,
)

NAV_PAGES = [
    "Dashboard",
    "Trading Journal",
    "AI Assistant",
    "Memory Intelligence",
    "AI Decision Review",
]

st.set_page_config(
    page_title="TradeMind PA 3.0",
    page_icon="🧠",
    layout="wide",
    initial_sidebar_state="expanded",
)


def main():
    if "nav_page" not in st.session_state or st.session_state.nav_page not in NAV_PAGES:
        st.session_state.nav_page = "Dashboard"

    apply_royal_heritage_theme()
    render_sidebar_branding()

    page = st.sidebar.radio(
        "Navigation",
        NAV_PAGES,
        key="nav_page",
        label_visibility="collapsed",
    )

    render_sidebar_creed()

    if page == "Dashboard":
        render_dashboard()

    elif page == "Trading Journal":
        render_journal()

    elif page == "AI Assistant":
        render_assistant()

    elif page == "Memory Intelligence":
        render_memory_centre()

    elif page == "AI Decision Review":
        render_decision_review()


if __name__ == "__main__":
    main()
