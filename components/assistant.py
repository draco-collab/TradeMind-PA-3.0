import streamlit as st

from services.assistant_logic import ask_trademind


def render_assistant():

    st.title("TradeMind AI Assistant")
    st.caption(
        "Your experiences become insights through persistent memory."
    )

    st.divider()

    st.subheader("Ask Your Trading Memory")

    st.info(
        "Ask questions about your previous simulated trades, "
        "decisions, strategies and risk-rule experiences."
    )

    # Initialize conversation history
    if "trademind_chat" not in st.session_state:
        st.session_state.trademind_chat = []

    # Display previous messages
    for message in st.session_state.trademind_chat:

        with st.chat_message(message["role"]):
            st.markdown(message["content"])

    # User input
    question = st.chat_input(
        "Ask TradeMind about your previous experiences..."
    )

    if question:

        st.session_state.trademind_chat.append({
            "role": "user",
            "content": question
        })

        with st.chat_message("user"):
            st.markdown(question)

        with st.chat_message("assistant"):

            with st.spinner(
                "Recalling memories and analysing experiences..."
            ):

                result = ask_trademind(question)

            if result["success"]:

                st.markdown(result["answer"])

                memories = result.get("memories", [])

                with st.expander(
                    f"View retrieved memories ({len(memories)})"
                ):

                    if memories:
                        for memory in memories:
                            st.markdown(
                                f"- {memory['text']}"
                            )
                    else:
                        st.write(
                            "No relevant previous memories were found."
                        )

                st.session_state.trademind_chat.append({
                    "role": "assistant",
                    "content": result["answer"]
                })

            else:

                st.error(result["answer"])

    st.divider()

    st.caption(
        "TradeMind provides educational analysis of simulated "
        "trading experiences. It does not provide real-money "
        "trading instructions or financial advice."
    )
