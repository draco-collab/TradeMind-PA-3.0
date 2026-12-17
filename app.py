import streamlit as st

from components.dashboard import render_dashboard
from components.journal import render_journal
from components.assistant import render_assistant


st.set_page_config(
    page_title="TradeMind PA 3.0",
    page_icon="🧠",
    layout="wide",
    initial_sidebar_state="expanded"
)


def main():

    st.sidebar.title("🧠 TradeMind PA 3.0")
    st.sidebar.caption("Your Personal Trading Intelligence")

    st.sidebar.divider()

    page = st.sidebar.radio(
        "Navigation",
        [
            "Dashboard",
            "Trading Journal",
            "AI Assistant"
        ]
    )

    st.sidebar.divider()

    st.sidebar.info(
        "Remember your decisions. "
        "Learn from your experiences. "
        "Challenge recurring mistakes."
    )

    if page == "Dashboard":
        render_dashboard()

    elif page == "Trading Journal":
        render_journal()

    elif page == "AI Assistant":
        render_assistant()


if __name__ == "__main__":
    main()
