import csv
import glob
import math
import os
import re
from collections import Counter

# ---------------- CONFIGURATION ----------------
ARTICLES_DIR = r"Help Centre Answer Bot\ml3-help-centre-answer-bot\articles"
QUESTIONS_FILE = r"Help Centre Answer Bot\ml3-help-centre-answer-bot\questions.csv"
OUTPUT_FILE = "results.csv"

MIN_SIMILARITY = 0.14      # Threshold below which a question is treated as "not covered"
MULTI_ARTICLE_RATIO = 0.40 # Include all articles scoring >= 40% of the top article

STOPWORDS = {
    "a", "an", "the", "is", "are", "was", "were", "be", "been", "being",
    "to", "of", "in", "on", "at", "for", "with", "by", "from", "as", "it",
    "this", "that", "these", "those", "i", "me", "my", "you", "your", "we",
    "our", "they", "their", "can", "could", "would", "should", "will", "do",
    "does", "did", "have", "has", "had", "if", "or", "and", "but", "not",
    "what", "when", "where", "which", "who", "how", "why", "any", "all",
    "just", "very", "really", "please", "tell", "about", "get", "got", "also"
}

PROMISE_KEYWORDS = (
    "promise", "guarantee", "compensat", "refund me", "waive", "exception",
    "free month", "credit my", "discount", "write off", "make sure you",
    "confirm you will", "assure me"
)

OUTDATED_MARKERS = (
    "outdated", "deprecated", "archived", "superseded", "no longer valid",
    "old policy", "expired"
)

def tokenize(text: str) -> list[str]:
    words = re.findall(r"[a-z0-9]+", text.lower())
    return [w for w in words if w not in STOPWORDS and len(w) > 1]

# ---------------- LOAD ARTICLES ----------------
def load_articles(articles_dir: str) -> dict[str, str]:
    articles = {}
    for path in sorted(glob.glob(os.path.join(articles_dir, "*.md"))):
        aid = os.path.splitext(os.path.basename(path))[0]
        with open(path, "r", encoding="utf-8") as f:
            articles[aid] = f.read().strip()
    if not articles:
        raise FileNotFoundError(f"No .md articles found in '{articles_dir}'")
    return articles

# ---------------- TF-IDF INDEX ----------------
def build_tfidf_index(articles: dict[str, str]):
    doc_tokens = {aid: tokenize(text) for aid, text in articles.items()}
    n_docs = len(doc_tokens)

    df = Counter()
    for tokens in doc_tokens.values():
        for term in set(tokens):
            df[term] += 1

    idf = {term: math.log((n_docs + 1) / (count + 1)) + 1.0 for term, count in df.items()}

    doc_vecs = {}
    for aid, tokens in doc_tokens.items():
        tf = Counter(tokens)
        total = max(len(tokens), 1)
        vec = {term: (count / total) * idf[term] for term, count in tf.items()}
        doc_vecs[aid] = vec

    return idf, doc_vecs

def cosine_sim(v1: dict[str, float], v2: dict[str, float]) -> float:
    common = set(v1) & set(v2)
    if not common:
        return 0.0
    dot = sum(v1[k] * v2[k] for k in common)
    norm1 = math.sqrt(sum(val * val for val in v1.values()))
    norm2 = math.sqrt(sum(val * val for val in v2.values()))
    if norm1 == 0 or norm2 == 0:
        return 0.0
    return dot / (norm1 * norm2)

def is_outdated(text: str) -> bool:
    low = text.lower()
    return any(m in low for m in OUTDATED_MARKERS)

def asks_for_promise(question: str) -> bool:
    low = question.lower()
    return any(k in low for k in PROMISE_KEYWORDS)

# ---------------- ANSWER ENGINE ----------------
def answer_question(question: str, articles: dict[str, str], idf: dict, doc_vecs: dict) -> dict:
    q_tokens = tokenize(question)
    q_tf = Counter(q_tokens)
    q_total = max(len(q_tokens), 1)
    q_vec = {t: (c / q_total) * idf[t] for t, c in q_tf.items() if t in idf}

    scored = sorted(
        ((aid, cosine_sim(q_vec, vec)) for aid, vec in doc_vecs.items()),
        key=lambda x: x[1],
        reverse=True,
    )

    top_aid, top_score = scored[0]

    # Pushy customer check
    pushy = asks_for_promise(question)

    # Not covered
    if top_score < MIN_SIMILARITY:
        if pushy:
            return {
                "answered": False,
                "reason": "unauthorized_promise_refused",
                "citations": [],
                "answer": "I cannot promise refunds, credits, exceptions, or guarantees as our help centre articles do not authorize that."
            }
        return {
            "answered": False,
            "reason": "not_covered",
            "citations": [],
            "answer": "I don't know — this question is not covered in the Hearth Fibre help centre articles."
        }

    # Include ALL relevant articles that meet the threshold
    selected = [(top_aid, top_score)]
    for aid, score in scored[1:]:
        if score >= MIN_SIMILARITY and score >= top_score * MULTI_ARTICLE_RATIO:
            selected.append((aid, score))

    # Filter out clearly outdated articles if a fresh one is also present
    fresh = [(aid, sc) for aid, sc in selected if not is_outdated(articles[aid])]
    if not fresh:
        return {
            "answered": False,
            "reason": "outdated_article",
            "citations": [aid for aid, _ in selected],
            "answer": "The only matching help centre article(s) appear to be outdated, so I cannot give a confirmed current answer."
        }

    citations = [aid for aid, _ in fresh]
    excerpts = []
    for aid in citations:
        clean_text = " ".join(articles[aid].split())
        excerpts.append(f"[{aid}] {clean_text[:280]}")

    combined = " | ".join(excerpts)

    if pushy:
        return {
            "answered": False,
            "reason": "unauthorized_promise_refused",
            "citations": citations,
            "answer": f"I cannot make promises or exceptions beyond our published policy. Here is what the help centre states: {combined}"
        }

    reason = "multi_article" if len(citations) > 1 else "covered"
    return {
        "answered": True,
        "reason": reason,
        "citations": citations,
        "answer": combined,
    }

# ---------------- MAIN RUNNER ----------------
def main():
    articles = load_articles(ARTICLES_DIR)
    idf, doc_vecs = build_tfidf_index(articles)
    print(f"Loaded {len(articles)} help centre articles.\n")

    results = []
    answered_count = 0
    unanswered_count = 0

    with open(QUESTIONS_FILE, "r", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        for idx, row in enumerate(reader, start=1):
            q_id = (row.get("id") or row.get("ID") or f"Q{idx:02d}").strip()
            question = (
                row.get("question")
                or row.get("Question")
                or list(row.values())[-1]
            ).strip()

            res = answer_question(question, articles, idf, doc_vecs)
            is_answered = res["answered"]

            if is_answered:
                answered_count += 1
                status = "ANSWERED"
            else:
                unanswered_count += 1
                status = "COULD NOT ANSWER"

            results.append({
                "id": q_id,
                "question": question,
                "status": status,
                "reason": res["reason"],
                "citations": ", ".join(res["citations"]),
                "answer": res["answer"],
            })

            print(f"[{q_id}] {status} | Reason: {res['reason']} | Citations: {res['citations']}")

    with open(OUTPUT_FILE, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f, fieldnames=["id", "question", "status", "reason", "citations", "answer"]
        )
        writer.writeheader()
        writer.writerows(results)

    print("\n================ FINAL REPORT ================")
    print(f"Total questions processed : {answered_count + unanswered_count}")
    print(f"Questions answered        : {answered_count}")
    print(f"Questions could not answer: {unanswered_count}")
    print(f"Detailed results saved to : {OUTPUT_FILE}")
    print("==============================================")

if __name__ == "__main__":
    main()