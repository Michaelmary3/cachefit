import json
import logging
import os
from functools import lru_cache
from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from engine import FAQ, FLAG, answer, summarize, traffic, verdict

app = FastAPI(title="CacheFit")
logger = logging.getLogger(__name__)

class Question(BaseModel):
    question: str = Field(min_length=1, max_length=300)

@lru_cache
def flagsmith_client(key):
    from flagsmith import Flagsmith

    return Flagsmith(environment_key=key, enable_events=True)

def resolve_policy(client, identity):
    flag = client.get_experiment_flag(FLAG, identifier=identity)
    if not flag or not flag.enabled or not flag.experiment or not flag.experiment.in_experiment:
        raise ValueError("No experiment assignment. Start the experiment with 100% enrollment.")
    if flag.value == "control":
        return "control", None, bool(flag.variant)
    config = json.loads(flag.value)
    threshold = config.get("threshold") if isinstance(config, dict) else None
    if flag.variant != "cache" or type(threshold) not in (int, float) or not 0 <= threshold <= 1:
        raise ValueError("Set the keyed cache variation to a JSON threshold between 0 and 1.")
    return "cache", threshold, True

@app.get("/")
def home():
    return FileResponse(Path(__file__).with_name("index.html"))

@app.get("/api/config")
def config():
    return {"connected": bool(os.environ.get("FLAGSMITH_ENVIRONMENT_KEY"))}

@app.post("/api/try")
def try_question(request: Question):
    # Side-by-side inspection never adds exposures to the experiment.
    return {
        "control": answer(request.question, None),
        "cache": answer(request.question, 0.70),
    }

@app.post("/api/run")
def run_experiment():
    key = os.environ.get("FLAGSMITH_ENVIRONMENT_KEY")
    run_id = f"cachefit-{uuid4().hex[:12]}"
    rows = {"control": [], "cache": []}
    missing_control_labels = 0
    try:
        client = flagsmith_client(key) if key else None
        for index, (query, expected, category) in enumerate(traffic()):
            identity = f"{run_id}-{index}"
            if client:
                variant, threshold, exposure_label_present = resolve_policy(client, identity)
                missing_control_labels += not exposure_label_present
            else:
                variant, threshold = ("control", None) if index % 2 == 0 else ("cache", 0.70)
            outcome = answer(query, threshold, expected)
            if client and outcome["api_call"]:
                client.track_event("api_call", identifier=identity)
            if client and outcome["correct"]:
                client.track_event("correct_answer", identifier=identity)
            rows[variant].append(outcome | {"category": category})
    except (ImportError, TypeError, ValueError, RuntimeError, OSError) as error:
        raise HTTPException(502, f"Experiment stopped after {sum(map(len, rows.values()))} completed cases. "
                            f"Check the SDK, environment and flag settings ({type(error).__name__}).") from error
    if missing_control_labels:
        logger.warning("Flagsmith returned no exposure label for %d control assignments.", missing_control_labels)
    control, treatment = (summarize(rows[variant]) for variant in ("control", "cache"))
    misses = []
    for variant, outcomes in rows.items():
        seen = set()
        for row in outcomes:
            if row["correct"] or row["question"] in seen:
                continue
            seen.add(row["question"])
            misses.append({
                "variant": variant,
                "question": row["question"],
                "expected": FAQ[row["expected"]][0],
                "returned": FAQ[row["answer_id"]][0] if row["answer_id"] else "No match",
                "source": "Upstream fixture" if row["api_call"] else "Cache",
            })
    return {"mode": "Flagsmith" if key else "Local preview", "run_id": run_id,
            "control": control, "cache": treatment, "verdict": verdict(control, treatment), "misses": misses}
