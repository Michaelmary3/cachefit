import csv
import math
import random
import re
from collections import Counter
from pathlib import Path

FLAG = "support_cache_policy"
TARGET_NET_LIFT = 0.20

# Small, inspectable vocabulary for the demo cache. The upstream fixture uses
# its own intent rules and never receives the benchmark label.
ALIASES = {
    "membership": "subscription", "plan": "subscription", "quit": "cancel",
    "end": "cancel", "cancelling": "cancel", "suspend": "pause", "freeze": "pause",
    "hold": "pause", "twice": "duplicate", "double": "duplicate", "repeated": "duplicate",
    "refunded": "refund", "receipt": "invoice", "copy": "download", "save": "download",
    "forgot": "reset", "lost": "reset", "profile": "account", "erase": "delete",
    "deletion": "delete", "information": "data", "backup": "export",
    "teammate": "member", "revoke": "remove", "replace": "change",
    "update": "change", "better": "upgrade", "pro": "upgrade",
}
STOP = set("a an and as because but can do for from get how i in is it me my of on or the to want where with you".split())

with Path(__file__).with_name("faq.tsv").open(encoding="utf-8") as file:
    FAQ = {
        answer_id: (question, answer, tuple(samples))
        for answer_id, question, answer, *samples in csv.reader(file, delimiter="\t")
    }

UPSTREAM_RULES = (
    ("export", r"export|personal data|account information|backup"),
    ("invoice", r"invoice|receipt"),
    ("delete", r"delete.*account|erase|profile and data|account deletion"),
    ("reset", r"password"),
    ("seat", r"member\b|teammate|kick.*user"),
    ("card", r"card|payment method"),
    ("upgrade", r"upgrade|higher tier|basic to pro|better plan"),
    ("refund", r"refund|double charge|billed twice|repeated payment"),
    ("pause", r"pause|suspend|on hold|freeze"),
    ("cancel", r"cancel|recurring billing|end membership|quit|disable plan renewal"),
)

def features(question):
    words = re.findall(r"[a-z]+", question.lower())
    return Counter(ALIASES.get(word, word) for word in words if word not in STOP)

def cosine(left, right):
    norms = math.sqrt(sum(n * n for n in left.values()) * sum(n * n for n in right.values()))
    return sum(n * right[word] for word, n in left.items()) / norms if norms else 0.0

CACHE = {answer_id: features(faq[0]) for answer_id, faq in FAQ.items()}

def upstream(question):
    for answer_id, pattern in UPSTREAM_RULES:
        if re.search(pattern, question.lower()):
            return answer_id
    return None

def answer(question, threshold, expected=None):
    vector = features(question)
    nearest_id, similarity = max(
        ((answer_id, cosine(vector, cached)) for answer_id, cached in CACHE.items()),
        key=lambda candidate: candidate[1],
    )
    used_upstream = threshold is None or similarity < threshold
    answer_id = upstream(question) if used_upstream else nearest_id
    return {
        "question": question,
        "answer_id": answer_id,
        "answer": FAQ[answer_id][1] if answer_id else "I couldn't match that question to a support policy.",
        "api_call": used_upstream,
        "nearest_id": nearest_id,
        "similarity": round(similarity, 3),
        "expected": expected,
        "correct": answer_id == expected if expected is not None else None,
    }

def traffic():
    workload = [
        (query, answer_id, category)
        for answer_id, (_, _, examples) in FAQ.items()
        for query, category in zip(examples, ("close match", "paraphrase", "paraphrase", "near miss", "paraphrase"))
    ]
    cases = workload * 4
    random.Random(20261128).shuffle(cases)
    return cases

def summarize(rows):
    searches = len(rows)
    calls = sum(row["api_call"] for row in rows)
    correct = sum(row["correct"] is True for row in rows)
    wrong = searches - correct
    return {
        "searches": searches, "calls": calls, "correct": correct, "wrong": wrong,
        "accuracy": correct / searches if searches else None,
        "call_rate": calls / searches if searches else None,
        "net": (correct - wrong) / calls if calls else None,
    }

def verdict(control, treatment):
    baseline = control["net"]
    candidate = treatment["net"]
    if baseline is None or candidate is None:
        return "Net score comparison unavailable. Each version needs at least one upstream call."
    if baseline <= 0:
        return (f"Net correct per call: {baseline:.2f} for control and {candidate:.2f} for cache-first. "
                "The percentage improvement target requires a positive control score.")

    lift = (candidate - baseline) / baseline
    scores = f"Net correct per call: {baseline:.2f} for control and {candidate:.2f} for cache-first."
    if lift + 1e-9 >= TARGET_NET_LIFT:
        return f"{scores} Cache-first met the 20% improvement target on this replay ({lift:+.1%})."
    return f"{scores} Cache-first missed the 20% improvement target on this replay ({lift:+.1%})."
