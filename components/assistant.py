import streamlit as st

from components.theme import (
    apply_royal_heritage_theme,
    get_gold_icon_svg,
    render_disclaimer_footer,
    render_gold_divider,
    render_memory_insight_card,
    render_page_header,
    render_section_header,
)
from services.assistant_logic import ask_trademind

_STARTER_PROMPTS = [
    "What patterns appear in my recent winning trades?",
    "Which risk rules did I follow in past trades?",
    "How has my breakout strategy performed so far?",
]


def _render_retrieved_memories(memories: list, expanded: bool = False) -> None:
    """Render retrieved Hindsight memories inside a gold-accented insight panel."""
    with st.expander(f"View retrieved memories ({len(memories)})", expanded=expanded):
        if memories:
            badge_icon = get_gold_icon_svg("memory", size=14)
            st.markdown(
                f'<div class="tm-memory-highlight-banner">{badge_icon}'
                "<span>Hindsight Memory Evidence</span></div>",
                unsafe_allow_html=True,
            )
            for idx, memory in enumerate(memories, start=1):
                text = memory.get("text", "")
                if text:
                    render_memory_insight_card(
                        index=idx,
                        text=text,
                        memory_type=memory.get("type", "memory"),
                    )
        else:
            st.write("No relevant previous memories were found.")


def render_assistant():
    apply_royal_heritage_theme()

    render_page_header(
        title="TradeMind AI Assistant",
        subtitle="Your experiences become insights through persistent memory.",
        badge_label="Hindsight + Gemini",
    )

    render_gold_divider()

    render_section_header(
        "Ask Your Trading Memory",
        icon_name="assistant",
        subtitle="Evidence-based analysis grounded in stored trades",
    )

    guidance_icon = get_gold_icon_svg("memory", size=18)
    st.markdown(
        f"""
        <div class="tm-guidance-card">
            <div style="flex-shrink:0; margin-top:2px;">{guidance_icon}</div>
            <div class="tm-guidance-text">
                Ask questions about your previous simulated trades,
                decisions, strategies and risk-rule experiences.
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Initialize conversation history
    if "trademind_chat" not in st.session_state:
        st.session_state.trademind_chat = []

    selected_starter = None
    if not st.session_state.trademind_chat:
        cols = st.columns(len(_STARTER_PROMPTS))
        for idx, (col, prompt_text) in enumerate(zip(cols, _STARTER_PROMPTS)):
            with col:
                if st.button(
                    prompt_text,
                    key=f"assistant_starter_{idx}",
                    type="secondary",
                    width="stretch",
                ):
                    selected_starter = prompt_text

    # Display previous messages
    for message in st.session_state.trademind_chat:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])
            if message["role"] == "assistant" and "memories" in message:
                _render_retrieved_memories(message["memories"], expanded=False)

    # User input
    typed_question = st.chat_input(
        "Ask TradeMind about your previous experiences..."
    )
    question = typed_question or selected_starter

    if question:
        st.session_state.trademind_chat.append(
            {
                "role": "user",
                "content": question,
            }
        )

        with st.chat_message("user"):
            st.markdown(question)

        with st.chat_message("assistant"):
            with st.spinner("Recalling memories and analysing experiences..."):
                result = ask_trademind(question)

            if result["success"]:
                st.markdown(result["answer"])

                memories = result.get("memories", [])
                _render_retrieved_memories(memories, expanded=bool(memories))

                st.session_state.trademind_chat.append(
                    {
                        "role": "assistant",
                        "content": result["answer"],
                        "memories": memories,
                    }
                )
            else:
                st.error(result["answer"])

    render_gold_divider()

    render_disclaimer_footer(
        "TradeMind provides educational analysis of simulated "
        "trading experiences. It does not provide real-money "
        "trading instructions or financial advice."
    )
