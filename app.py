import streamlit as st

from components.assistant import render_assistant
from components.dashboard import render_dashboard
from components.journal import render_journal
from components.theme import (
    apply_royal_heritage_theme,
    render_sidebar_branding,
    render_sidebar_creed,
)

st.set_page_config(
    page_title="TradeMind PA 3.0",
    page_icon="🧠",
    layout="wide",
    initial_sidebar_state="expanded",
)


def main():
    apply_royal_heritage_theme()
    render_sidebar_branding()

    page = st.sidebar.radio(
        "Navigation",
        [
            "Dashboard",
            "Trading Journal",
            "AI Assistant",
        ],
        label_visibility="collapsed",
    )

    render_sidebar_creed()

    if page == "Dashboard":
        render_dashboard()

    elif page == "Trading Journal":
        render_journal()

    elif page == "AI Assistant":
        render_assistant()


if __name__ == "__main__":
    main()
