# Loom script: Roadmap Check-in, recorded-call version (target 90 s)

No live call, because the project's LiveKit Inference credits ran out on Dec 1, 2026. Everything on screen is real:
a recorded simulation call on LiveKit Cloud, its transcript, the rollup rebuilt from that call's own tool
calls, and tests run live. Nothing needs Inference credits.

## Prep (about 10 min)

1. **Rebuild the rollup and transcript** (offline, no credits):
   ```bash
   uv run python demo/replay_rollup.py demo/run-SR_Zsci9mRaGTJv.json SRJ_Q2iNvyCdjJTr
   ```
2. **Browser tab 1: the simulation run on LiveKit Cloud.**
   (cloud.livekit.io → your project → Simulations → run `SR_Zsci9mRaGTJv`)
   Find the scenario "Pushes back once when at risk but the date holds…" and open **sample 3**
   (`SRJ_Q2iNvyCdjJTr`), so its transcript is one click away. Check that the run shows 15/15 and pass^3 5/5.
3. **VS Code, three tabs:**
   - `demo/transcript-SRJ_Q2iNvyCdjJTr.md` in Markdown preview (a backup if the dashboard is slow)
   - `out/checkin-priya-2026-12-01.md` in Markdown preview (shows the strikethrough dates)
   - `src/checkin.py`, scrolled to `drift_flags` (the three drift rules)
4. **Terminal:** large font (about 18 pt), in the project folder, cleared. Paste this but don't run it yet:
   ```bash
   uv run pytest -q
   ```
5. Close notifications. Do one practice read-through with a timer.

## Script

**1. Hook (about 10 s, on camera or over the transcript)**
> "Your posting says you'd rather remove a meeting than add one. So I built a LiveKit voice agent that replaces
> the weekly roadmap review. Each PM calls in for three minutes, and the agent keeps the roadmap honest."

**2. The call (about 35 s). Show the dashboard transcript (or the VS Code preview) and scroll as you talk**
> "This is a real call from LiveKit's simulation runner: my agent on one side, a simulated PM on the other.
> Telephony wizard: on track, nothing to see. Dashboard: she says *at risk*, but *the date still holds*."

Pause on the agent's line:
> *"Since we're at risk but the target date of March sixth still holds, can you tell me what makes you confident
> the date won't move?"*

> "It pushes back once. She admits it won't hold, so it moves the date two weeks. Billing alerts: off track, and a
> decision that's 'not my call'. It asks who decides: the Head of Product. Then it reads back both moved dates
> and hangs up by itself."

**3. The output (about 15 s). Switch to the rollup preview**
> "This is what the head of product reads instead of sitting in a meeting: what moved, with the old dates struck
> through, who owns each decision, and what's still unresolved, which here is nothing."

**4. Why it's trustworthy (about 20 s). Show `drift_flags`, then run the tests**
> "The drift rules are plain code, not prompt: at risk but the date didn't move, no blocker, a decision nobody
> owns. Code also enforces 'push back once' and refuses answers the PM never gave. I caught the model inventing
> those with LiveKit's debugger."

Run `uv run pytest -q` → **17 passed**.
> "Seventeen unit tests, and five simulation scenarios that all passed three runs out of three."

**5. Close (about 10 s)**
> "One honest note: I tested it hard enough to use up my free Inference credits, so this is a recorded call, not a
> live one. That's in my friction log, along with what I'd change: show what a simulation run will cost before it
> starts. Thanks for watching."

## If something goes wrong

- **Dashboard slow or asking for a login:** use the VS Code transcript preview. It's the same call, exported from that run.
- **pytest prints warnings:** fine, as long as it says 17 passed.
- **Running long:** cut step 4 down to just the pytest line.
