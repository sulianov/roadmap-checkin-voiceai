"""Rebuild a check-in rollup from a recorded simulation run, with no LLM calls.

Replays the record_update arguments the agent actually sent in one simulated
call (from `lk agent simulate export <RUN_ID>`) through src/checkin.py, the
same code the agent's tools call, and writes the rollup to out/. It also
prints the call transcript as Markdown.

    uv run python demo/replay_rollup.py demo/run-SR_Zsci9mRaGTJv.json SRJ_Q2iNvyCdjJTr
"""

import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from checkin import CheckIn, Update, load_roadmap  # noqa: E402


def main(run_file: str, job_id: str) -> None:
    run = json.loads(Path(run_file).read_text())
    items = run["summary"]["chat_history"][job_id]["items"]
    job = next(j for j in run["run"]["jobs"] if j["id"] == job_id)
    started = job["started_at"][:10]

    checkin = CheckIn(pm="Priya", roadmap=load_roadmap(ROOT / "data" / "roadmap.json"))
    lines = [
        f"# Recorded check-in: simulation {run['run']['id']} / {job_id}",
        f"_Scenario: {job['label']} · {started} · status {job['status']}_",
        "",
    ]
    for item in items:
        ((kind, v),) = item.items()
        if kind == "message":
            text = " ".join(c.get("text", "") for c in v.get("content", []))
            who = "Agent" if v["role"] == "ASSISTANT" else "Priya (simulated)"
            lines.append(f"**{who}:** {text}\n")
        elif kind == "function_call" and v["name"] == "record_update":
            args = {k: (val or "") for k, val in json.loads(v["arguments"]).items()}
            checkin.record(Update(**args))
            lines.append(
                f"> tool `record_update` {args['initiative_id']}: {args['status']}, {args['target_date']}\n"
            )
        elif kind == "function_call" and v["name"] == "finish_checkin":
            lines.append("> tool `finish_checkin`\n")

    path = checkin.save(ROOT / "out", today=date.fromisoformat(started))
    transcript = ROOT / "demo" / f"transcript-{job_id}.md"
    transcript.write_text("\n".join(lines))
    print(f"rollup:     {path.relative_to(ROOT)}")
    print(f"transcript: {transcript.relative_to(ROOT)}")


if __name__ == "__main__":
    main(*sys.argv[1:3])
