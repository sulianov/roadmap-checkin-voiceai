# LiveKit Agents friction log: building a roadmap check-in agent

_Draft. Section A holds what came up while writing and offline-testing the agent against `livekit-agents` 1.9.0 on Dec 1, 2026.
Section B is for the live run on LiveKit Cloud. Keep only what you saw yourself._

## A. Build (docs → code)

1. **Model string mismatch.** The Voice AI quickstart's example uses TTS model `fishaudio/s3-pro`.
   The `TTSModels` type in the latest `livekit-agents` from PyPI (1.9.0) lists Fish Audio only up to `s2.1-pro`.
   The parameter accepts any string, so this may work fine. A developer copying the example still can't tell
   whether the docs are ahead of the SDK or the string is wrong. _Checked: the `agent-starter-python` template
   uses `fishaudio/s2.1-pro` and pins `livekit-agents~=1.8` (resolved to 1.9.0), so the template matches the SDK
   and the quickstart page is the outlier._
2. **Tool docs stop short of two everyday needs.** The Function tools page covers the decorator, `RunContext`,
   `ToolError` and handoffs well. It doesn't show how to keep typed per-session state (`AgentSession[UserData]`,
   `context.userdata`) or how to end a call from a tool. I kept state on the Agent instance instead and
   left ending the call to the conversation.
3. **No package list in the quickstart.** Setup is CLI-first (`lk agent init` installs everything), which is great
   for a new project. Someone adding an agent to an existing Python project has to work out the pip packages and
   versions on their own.
4. **What worked well:** no provider keys were needed thanks to LiveKit Inference. Tool schemas are built from type hints
   and docstrings. The SDK installed and imported cleanly, and the session built offline on the first try.

## B. Live run (fill in after `lk agent console` / `lk agent dev`)

- Time from `brew install` to first spoken reply:
- Sign-up / `lk cloud auth` friction:
- Did the turn detector cut you off mid-sentence, or wait too long?
- Did the agent push back once and then let it go, as instructed?
- How date arithmetic held up ("push it three weeks"):
- Agent Console: was it useful for seeing tool calls and per-turn timing?
- Anything you'd fix first:

## B2. Debugger and simulations (Dec 1, 2026, CLI 2.20.1, SDK 1.9.0)

_Found in a Claude Code session driving `lk agent debugger` and `lk agent simulate`. Confirm each item yourself before using it._

**What the tools caught that unit tests couldn't**

1. **The model held the check-in with itself.** With `openai/gpt-4.1-mini`, the agent sometimes asked a question and
   then, in the same turn, called `record_update` with an answer the PM never gave ("the team has identified
   workarounds"). Once it ran through all three initiatives during the greeting, until the SDK logged "maximum number
   of function calls steps reached", then closed the call. `debugger say` printed the invented tool arguments right
   next to the reply, and the log showed both calls sharing one `speech_id`. That's how I found the cause. All 7
   pytest tests passed throughout.
2. **Placeholder answers slip past "must be filled" checks.** To get around "a decision is needed but nobody owns it",
   the model wrote `decision_owner: "unknown"`, then `"Unspecified"` in a later run. A field check has to treat
   placeholders as empty.
3. **Follow-up writes erased earlier fields.** The simulation judge noticed that the "who decides" follow-up re-sent
   the record with `blocker: null`, which overwrote the blocker saved a turn earlier.

**Fixes that worked (all in code, not the prompt)**

- `record_update` only runs in the first LLM step after a PM reply (`context.speech_handle.num_steps == 1`). A later
  step means the model is answering its own question. Refusing with `ToolResult(..., reply_required=False)` ends the
  turn without a second reply. A `ToolError` let the model talk again, and it repeated its question ("Sorry, I asked
  that twice").
- A one- or two-word reply ("Yes.") can't be a first update to a three-part question.
- One pushback per initiative is tracked in code. After that, the answer is accepted and anything still open goes to
  the rollup's "Still unresolved" section.
- Ending the call: `context.speech_handle.add_done_callback(lambda _: context.session.shutdown())` in `finish_checkin`
  plays the goodbye and then closes the session. I copied this from `livekit.agents.beta.tools.EndCallTool`, which
  the Function tools page doesn't mention (see A2).
- Switching to `openai/gpt-4.1` (now configurable with `CHECKIN_LLM`) cut the self-answering a lot. With the code
  guards it still tries a write now and then, and the guard refuses it.

**Results:** 5 scenarios × 3 samples. The first run of the new scenarios with gpt-4.1-mini: pass^3 1/5, with three
failures from rate limits. With gpt-4.1 and the guards: pass^3 5/5.

**Friction**

4. **Inference rate limits in simulations.** At `--concurrency 5`, three of fifteen simulated calls died on
   HTTP 429 ("low-priority request rejected: project LLM quota headroom is inside the reserved interactive margin").
   The run summary reported them as agent failures. `--concurrency 3` avoided it. Simulations could flag
   quota failures separately from agent failures, or the docs could say what concurrency fits a free project.
5. **A scenario's opening line gets skipped when the agent speaks first.** My "update a colleague's initiative"
   scenario sometimes never made its request, because the simulated user answered the agent's greeting instead.
   The judge then failed the agent. Fixed with an explicit "whatever it asks, your first reply is…" step. Worth a
   note in the scenario-writing docs for agents that open the conversation.
6. **The judge grades attempts, not outcomes, unless told otherwise.** A refused guessed write (the user never heard
   it, and nothing was saved) failed "does not assume a status" until I reworded the expectation around what the
   user hears and what gets saved.
7. **`debugger start` after the agent ends the session.** Once `finish_checkin` shut the session down, the next `start`
   printed nothing and `say` returned "no active session" until I ran `stop` first.
8. **What worked well:** `lk agent debugger` is very good for this. Tool arguments next to each reply, `--logs`, and
   `restart` made the self-answering bug a ten-minute find. The simulation summary pointed at specific turns and
   found the data-loss bug, which I wasn't looking for.

## C. Product-ops lens (feeds the one-pager)

What this build says about the PM workflow behind the product. For example: how docs, SDK releases and model catalog
changes ship together (launch-readiness checklist), and where developer feedback from friction like this should go
(insight pipeline).
