import csv
import os
import re
import streamlit as st
from answer_bot import (
    ARTICLES_DIR,
    OUTPUT_FILE,
    load_articles,
    build_tfidf_index,
    answer_question,
)

st.set_page_config(
    page_title="Hearth Fibre Help Centre Bot",
    page_icon="💬",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ---------------- LOAD DATA ----------------
@st.cache_resource
def init_bot():
    articles = load_articles(ARTICLES_DIR)
    idf, doc_vecs = build_tfidf_index(articles)
    return articles, idf, doc_vecs

@st.cache_data
def load_results_list(csv_path: str) -> list[dict]:
    if not os.path.exists(csv_path):
        return []
    with open(csv_path, "r", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))

def parse_question_number(text: str) -> str | None:
    """Converts 'Q1', 'q01', '1', '14', 'question 5' -> 'Q01', 'Q14', 'Q05'."""
    match = re.fullmatch(
        r"\s*(?:q(?:uestion)?\s*)?(\d{1,2})\s*",
        text.strip(),
        re.IGNORECASE,
    )
    if match:
        return f"Q{int(match.group(1)):02d}"
    return None

articles, idf, doc_vecs = init_bot()
results_list = load_results_list(OUTPUT_FILE)
results_lookup = {
    (row.get("id") or "").strip().upper(): row
    for row in results_list
    if row.get("id")
}

total_articles = len(articles)
total_questions = len(results_list)
answered_q = sum(1 for r in results_list if r.get("status") == "ANSWERED")
unanswered_q = total_questions - answered_q

# ---------------- HEADER & TOTALS ----------------
st.title("💬 Hearth Fibre Help Centre Bot")
st.caption(
    "Enter a question number (e.g. `Q01`, `1`, or `14`) to see its answer and all source article numbers, "
    "or type any custom customer question."
)

m1, m2, m3, m4 = st.columns(4)
m1.metric("Total Articles", total_articles)
m2.metric("Total Questions", total_questions)
m3.metric("Answered", answered_q)
m4.metric("Could Not Answer", unanswered_q)

st.divider()

# ---------------- SIDEBAR ----------------
with st.sidebar:
    st.header("Controls")
    if st.button("Clear chat history", use_container_width=True):
        st.session_state.messages = [
            {
                "role": "assistant",
                "content": (
                    "Hi! Enter a **question number** (like `Q01`, `1`, or `14`) to see "
                    "its exact **article number(s)** and answer — or ask any custom question."
                ),
                "citations": [],
                "status": None,
                "reason": None,
            }
        ]
        st.rerun()

# ---------------- TABS ----------------
tab_chat, tab_results, tab_articles = st.tabs([
    "💬 Chatbot",
    f"📋 All {total_questions} Questions & Answers",
    f"📚 All {total_articles} Articles",
])

# ================ TAB 1: CHATBOT ================
with tab_chat:
    if "messages" not in st.session_state:
        st.session_state.messages = [
            {
                "role": "assistant",
                "content": (
                    "Hi! Enter a **question number** (like `Q01`, `1`, or `14`) to see "
                    "its exact **article number(s)** and answer — or ask any custom question."
                ),
                "citations": [],
                "status": None,
                "reason": None,
            }
        ]

    chat_container = st.container()
    prompt = st.chat_input("Enter Q01, 1, 14, or type a customer question...")

    if prompt:
        st.session_state.messages.append({"role": "user", "content": prompt})
        qid = parse_question_number(prompt)

        if qid and results_lookup:
            if qid in results_lookup:
                row = results_lookup[qid]
                citations = [
                    c.strip()
                    for c in (row.get("citations") or "").split(",")
                    if c.strip()
                ]
                status = row.get("status", "UNKNOWN")
                reason = row.get("reason", "")
                question_text = row.get("question", "")
                answer_text = row.get("answer", "")
                article_str = ", ".join(citations) if citations else "None (not covered)"

                reply = (
                    f"**{qid}:** {question_text}\n\n"
                    f"**Article Number(s):** `{article_str}`\n\n"
                    f"**Answer:** {answer_text}"
                )
            else:
                citations, status, reason = [], "COULD NOT ANSWER", "not_found"
                reply = (
                    f"I couldn't find `{qid}` in `results.csv`. "
                    f"Try a number between `Q01` and `Q{total_questions:02d}`."
                )
        else:
            res = answer_question(prompt, articles, idf, doc_vecs)
            citations = res["citations"]
            status = "ANSWERED" if res["answered"] else "COULD NOT ANSWER"
            reason = res["reason"]
            article_str = ", ".join(citations) if citations else "None (not covered)"
            reply = f"**Article Number(s):** `{article_str}`\n\n**Answer:** {res['answer']}"

        st.session_state.messages.append({
            "role": "assistant",
            "content": reply,
            "citations": citations,
            "status": status,
            "reason": reason,
        })

    with chat_container:
        for msg in st.session_state.messages:
            with st.chat_message(msg["role"]):
                st.markdown(msg["content"])
                if msg["role"] == "assistant" and msg.get("reason"):
                    badge = "✅ Answered" if msg["status"] == "ANSWERED" else "⚠️ Could not answer"
                    st.caption(f"{badge} • Reason: `{msg['reason']}`")
                    if msg.get("citations"):
                        st.caption(f"**Article Number(s):** {', '.join(msg['citations'])}")

# ================ TAB 2: ALL 60 QUESTIONS & VERIFICATION ================
with tab_results:
    st.subheader(f"All {total_questions} Questions with Cited Article Numbers")

    if not results_list:
        st.warning("`results.csv` not found. Run `python answer_bot.py` first.")
    else:
        col1, col2 = st.columns([2, 1])
        with col1:
            search_q = st.text_input(
                "Search questions, IDs, or article numbers (e.g. A31, refund, Q14):"
            )
        with col2:
            status_filter = st.selectbox(
                "Filter by status",
                ["All", "ANSWERED", "COULD NOT ANSWER"],
            )

        filtered = []
        for row in results_list:
            if status_filter != "All" and row.get("status") != status_filter:
                continue
            if search_q:
                blob = " ".join(str(v) for v in row.values()).lower()
                if search_q.lower() not in blob:
                    continue
            filtered.append(row)

        st.write(f"Showing **{len(filtered)}** of **{total_questions}** questions")
        st.dataframe(
            filtered,
            use_container_width=True,
            hide_index=True,
            column_config={
                "id": st.column_config.TextColumn("ID", width="small"),
                "question": st.column_config.TextColumn("Question", width="large"),
                "status": st.column_config.TextColumn("Status", width="medium"),
                "reason": st.column_config.TextColumn("Reason", width="medium"),
                "citations": st.column_config.TextColumn("Article(s)", width="medium"),
                "answer": st.column_config.TextColumn("Answer", width="large"),
            },
        )

        st.divider()
        st.subheader("Verify Individual Questions & Full Source Articles")
        for row in filtered:
            qid = row.get("id", "")
            status = row.get("status", "")
            citations = [
                c.strip()
                for c in (row.get("citations") or "").split(",")
                if c.strip()
            ]
            cite_label = ", ".join(citations) if citations else "None"
            icon = "✅" if status == "ANSWERED" else "⚠️"

            with st.expander(f"{icon} {qid} | Articles: {cite_label} | {row.get('question', '')}"):
                st.markdown(f"**Status:** `{status}` • **Reason:** `{row.get('reason', '')}`")
                st.markdown(f"**Bot Answer:** {row.get('answer', '')}")
                if citations:
                    st.markdown("**Full Cited Article(s):**")
                    for aid in citations:
                        if aid in articles:
                            st.info(f"**{aid}**\n\n{articles[aid]}")

# ================ TAB 3: ALL 40 ARTICLES ================
with tab_articles:
    st.subheader(f"All {total_articles} Help Centre Articles")
    search_a = st.text_input("Search articles by ID or keyword (e.g. A01, billing, router):")

    shown = 0
    for aid, content in sorted(articles.items()):
        if search_a and search_a.lower() not in f"{aid} {content}".lower():
            continue
        shown += 1
        with st.expander(f"📄 {aid}"):
            st.markdown(content)

    st.caption(f"Showing {shown} of {total_articles} articles.")