# Roadmap Check-in: a voice agent that replaces a status meeting

A PM calls in for about three minutes instead of sitting through the weekly roadmap review.
The agent goes through each initiative they own (status, what changed, does the date hold) and pushes back
once when the answers don't add up:

- **At risk, but the date didn't move?** Asks whether the date really holds.
- **At risk with no blocker?** Asks what's in the way.
- **A decision with no owner?** Asks who decides.

When the call ends it writes a rollup to `out/`: a status table, dates that moved, decisions and blockers,
and anything still unresolved. The roadmap data is synthetic.

Built on LiveKit Agents (Python) with LiveKit Inference, so no OpenAI, Deepgram or Cartesia keys are needed.

**Demo video (90 s):** https://www.loom.com/share/e86f2584ee4246659c9942b88502fbcc
It shows a recorded call from LiveKit's simulation runner, because I used up the free Inference credits while
testing. [`demo/`](demo/) has that call's transcript and a script that rebuilds its rollup offline:
`uv run python demo/replay_rollup.py demo/run-SR_Zsci9mRaGTJv.json SRJ_Q2iNvyCdjJTr`.
What I ran into building it is in [FRICTION_LOG.md](FRICTION_LOG.md).

Built by Viacheslav Ulianov.

## Files

| Path | What it is |
|---|---|
| `src/agent.py` | The LiveKit voice agent: instructions, three function tools, session setup |
| `src/checkin.py` | Check-in logic (drift checks, rollup). Has no LiveKit dependency, so it's unit-tested offline |
| `data/roadmap.json` | Synthetic roadmap: 3 initiatives for "Priya", 1 for "Marco" |
| `tests/test_checkin.py` | 17 unit tests for the drift rules, placeholder answers, follow-up merges and the rollup |
| `scenarios.yaml` | 5 simulation scenarios: pushback, a reasoned answer, a vague "yes", an unowned decision, a colleague's initiative |

## Run it (macOS)

```shell
brew install livekit-cli
lk cloud auth                                   # free LiveKit Cloud sign-up in the browser
lk agent init roadmap-checkin --template agent-starter-python
cd roadmap-checkin
# copy this repo's src/agent.py, src/checkin.py, data/ and tests/ over the starter's files
uv sync
uv run pytest tests/test_checkin.py            # 17 passed
lk agent console                                # talk to it in the terminal
# or: lk agent dev  → open the Agent Console link → Start a session
```

To run it as a different PM, set `CHECKIN_PM=Marco` in `.env.local`.

## A call worth recording

1. INIT-101: "On track, step three shipped, date holds." The agent accepts it and moves on.
2. INIT-102: "At risk, trace ingest is slow, date holds." The agent asks whether the date really holds.
3. INIT-103: "Off track, the billing API slipped, push it three weeks." The agent works out the new date, then asks who decides on email-only alerts.
4. The agent reads back the summary. Then show `out/checkin-priya-<date>.md`.
