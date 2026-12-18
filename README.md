hearth-fibre-bot/
├── articles/               # Unzip your articles.zip here (A01.md – A40.md)
├── questions.csv           # Your 60 customer questions
├── answer_bot.py           # Main bot + evaluator + final report
├── requirements.txt        # Dependencies
└── README.md               # Documentation + Design Note
```[cite: 3, 4]

---

### 1. `README.md` (Includes Design Note)

Save this as `README.md` for your submission[cite: 3]:

```markdown
# Hearth Fibre — Help Centre Answer Bot

An AI-powered Help Centre Answer Bot for Hearth Fibre that answers customer questions strictly from the 40 help centre articles, cites the exact source articles for every answer, refuses unsupported or unauthorized requests, and prints a summary report of how many questions were answered vs. unanswered.

## Design Note: Running at 30,000 Chats/Day & Detecting Wrong Answers

* **Hybrid Retrieval + Caching:** For low latency and predictable cost at 30,000 chats/day, index articles with hybrid search (BM25 for exact policy terms/codes + dense embeddings for natural phrasing). Cache responses for frequent/identical queries to cut LLM calls drastically.
* **Strict Grounding & Refusal Gate:** Use a zero-temperature LLM prompt with retrieved top-k articles (or all 40 short articles while the KB stays small). Require structured JSON output with exact inline citations (`A01`, etc.), forbid extrapolation, and return a clear refusal (*"I don't know / not covered"*) whenever confidence or article coverage is insufficient.
* **Handling Outdated Articles & Policy Guardrails:** Attach `last_updated` and `status` metadata to every article so superseded/outdated docs are flagged or excluded automatically. Add a hard policy rule in the system prompt prohibiting unauthorized promises (refunds, credits, exceptions, custom timelines) even when a customer pushes back.
* **Scalable Async Infrastructure:** Place incoming chat requests behind a message queue (e.g., SQS/Kafka) with auto-scaling workers, per-user rate limiting, and circuit breakers/fallbacks so traffic spikes never cause timeouts or ungrounded responses.
* **Automated Wrong-Answer Detection (LLM-as-a-Judge):** Sample 5–10% of daily chats (plus 100% of escalations and thumbs-down chats) and score them asynchronously on **faithfulness** (is every claim directly supported by the cited article?) and **policy compliance** (did the bot make an unapproved promise?).
* **Closed-Loop Monitoring & Golden Set:** Track daily KPIs—refusal rate, citation rate, CSAT, and human escalation rate—and run a golden regression test suite (covering multi-article, outdated, unanswerable, and pushy-customer queries) before every prompt, retrieval, or model update.

## Setup & Usage

1. Install dependencies:
   ```bash
   pip install -r requirements.txt