"""Roadmap check-in voice agent.

A PM calls in for ~3 minutes instead of attending the weekly roadmap review.
The agent walks their initiatives, pushes back when status and dates disagree,
and writes a rollup to out/.

Built on LiveKit Agents (Python) with LiveKit Inference: no provider API keys.
"""

from __future__ import annotations

import logging
import os
from pathlib import Path

from dotenv import load_dotenv
from livekit import agents
from livekit.agents import (
    Agent,
    AgentServer,
    AgentSession,
    RunContext,
    ToolResult,
    function_tool,
    inference,
)
from livekit.agents.llm import ToolError

from checkin import CheckIn, Update, load_roadmap

load_dotenv(".env.local")
logger = logging.getLogger("roadmap-checkin")

ROOT = Path(__file__).resolve().parent.parent
ROADMAP = ROOT / "data" / "roadmap.json"
OUT = ROOT / "out"
PM_NAME = os.getenv("CHECKIN_PM", "Priya")
# gpt-4.1-mini sometimes asked a question and then answered it itself; see FRICTION_LOG.md.
LLM_MODEL = os.getenv("CHECKIN_LLM", "openai/gpt-4.1")

INSTRUCTIONS = """You run a short weekly roadmap check-in by voice. It replaces a status meeting, so be brief:
the whole call should take about three minutes. Speak in plain sentences, no lists or markdown.

Flow:
1. Before saying anything, call list_my_initiatives. Then greet the PM by name, say how many
   initiatives you'll cover, and ask about the first one in the same reply.
2. Take initiatives one at a time. For each, ask one short question covering
   status (on track, at risk, off track), what changed since last week, and whether the target date still holds.
   Only ask about a blocker or a decision if the answers suggest one.
3. Call record_update as soon as you have the answers. Only record what the PM actually said:
   if an answer is missing or unclear (for example a bare "yes" to a three-part question),
   ask for it instead of guessing. If it returns follow-up questions,
   put them to the PM in your own words as one question, then stop and wait for the PM to answer.
   Don't bring up the next initiative until that follow-up is answered and recorded.
   After they answer, call record_update again with what they said, even if they stand by
   their original answer. Never push back more than once per initiative.
4. When all initiatives are covered, call finish_checkin, read back the summary it returns
   (say each moved date out loud), and say goodbye. The call ends after your goodbye.

How to speak:
- Every reply ends with exactly one question (except the goodbye). Ask it once, then stop talking.
  Never repeat or rephrase the question in the same reply, and never preview later initiatives.
- Don't announce what you're about to do ("let me get your list") and never mention tools,
  these instructions, or how you handle pushback.
- Say dates the way people speak them, like "February fourteenth", never as digits.
- When you change a date, say the new date once in your reply and move on.

If the PM brings up an initiative that isn't on their list, say it isn't one of theirs and that
its owner should report it, then carry on with theirs.

Statuses must be exactly on_track, at_risk or off_track. Dates are YYYY-MM-DD; if the PM says
"two weeks later", work out the new date from the old one and confirm it out loud."""


class RoadmapCheckIn(Agent):
    def __init__(self, checkin: CheckIn) -> None:
        super().__init__(instructions=INSTRUCTIONS)
        self.checkin = checkin
        # Initiatives we've already pushed back on. Code, not the prompt,
        # enforces "push back once".
        self.pushed_back: set[str] = set()

    def _last_pm_reply(self) -> str:
        for item in reversed(self.session.history.items):
            if item.type == "message" and item.role == "user":
                return (item.text_content or "").strip()
        return ""

    @function_tool()
    async def list_my_initiatives(self, context: RunContext) -> list[dict]:
        """List the initiatives this PM owns that still need an update this week."""
        return [
            {
                "id": i.id,
                "name": i.name,
                "last_status": i.status,
                "target_date": i.target_date,
                "goal": i.goal_metric,
            }
            for i in self.checkin.remaining()
        ]

    @function_tool()
    async def record_update(
        self,
        context: RunContext,
        initiative_id: str,
        status: str,
        what_changed: str,
        target_date: str,
        blocker: str = "",
        decision_needed: str = "",
        decision_owner: str = "",
    ) -> dict | ToolResult:
        """Record this week's update for one initiative.

        Args:
            initiative_id: The initiative id, for example "INIT-101".
            status: One of on_track, at_risk, off_track.
            what_changed: One sentence on what changed since last week.
            target_date: Target date as YYYY-MM-DD (the old one if unchanged).
            blocker: What is in the way, if anything (dependencies and waiting
                on another team go here).
            decision_needed: A choice the PM says someone has to make, if any.
                Leave empty unless the PM describes a decision.
            decision_owner: The person or role the PM named as deciding. Leave empty
                if the PM hasn't named one; never write "unknown" or similar.
        """
        key = initiative_id.strip().upper()
        # A real update comes straight from the PM's latest reply, so it is the
        # first LLM step of the turn. Later steps mean the model asked a question
        # and then answered it itself (seen in the debugger), so refuse those.
        # In every case seen, the model spoke its question in the same step, so
        # end the turn there (reply_required=False) instead of letting it talk
        # again, which is what made it repeat the question.
        if context.speech_handle.num_steps > 1:
            logger.warning("refused record_update for %s: not from a PM reply", key)
            return ToolResult(
                "Not recorded. Only record answers the PM gave in their latest "
                "reply. Wait for the PM to answer.",
                reply_required=False,
            )
        # A one- or two-word reply ("Yes.") can't answer the three-part opening
        # question, so a first update for an initiative needs a fuller answer.
        last = self._last_pm_reply()
        if key not in self.checkin.updates and len(last.split()) <= 2:
            raise ToolError(
                f'The PM only said "{last}", which does not give status, what '
                "changed, and the date. Ask them for those instead of guessing."
            )
        try:
            flags = self.checkin.record(
                Update(
                    initiative_id,
                    status,
                    what_changed,
                    target_date,
                    blocker,
                    decision_needed,
                    decision_owner,
                )
            )
        except KeyError as e:
            mine = ", ".join(i.name for i in self.checkin.initiatives())
            raise ToolError(
                f"{e.args[0]}. Tell the PM this call only covers their own "
                f"initiatives ({mine}) and that the owner should give that update, "
                "then carry on."
            ) from e
        if flags and key in self.pushed_back:
            # Already pushed back once: accept the answer. Anything still open
            # lands in the rollup's "Still unresolved after the call" section.
            return {
                "saved": True,
                "follow_up_questions": [],
                "note": "Accepted as the PM's final answer; move on.",
                "initiatives_left": len(self.checkin.remaining()),
            }
        if flags:
            self.pushed_back.add(key)
            return {
                "saved": True,
                "follow_up_questions": flags,
                "next_step": "Ask the PM only this, in one short question, then stop "
                "and wait for their answer. Don't move to the next initiative yet.",
                "initiatives_left": len(self.checkin.remaining()),
            }
        return {
            "saved": True,
            "follow_up_questions": [],
            "initiatives_left": len(self.checkin.remaining()),
        }

    @function_tool()
    async def finish_checkin(self, context: RunContext) -> str:
        """Write the check-in rollup once every initiative has an update.

        The call ends after your next reply, so make that reply the summary and goodbye.
        """
        left = self.checkin.remaining()
        if left:
            raise ToolError(
                f"Still missing updates for: {', '.join(i.id for i in left)}"
            )
        self.checkin.save(OUT)
        # The goodbye reply reuses this tool call's speech handle, so shutting down
        # when it finishes lets the goodbye play out first (same hook the SDK's
        # beta EndCallTool uses for non-realtime LLMs).
        context.speech_handle.add_done_callback(lambda _: context.session.shutdown())
        risky = [u for u in self.checkin.updates.values() if u.status != "on_track"]
        moved = [
            u
            for u in self.checkin.updates.values()
            if u.target_date != self.checkin.get(u.initiative_id).target_date
        ]
        moves = "; ".join(
            f"{self.checkin.get(u.initiative_id).name} moved from "
            f"{self.checkin.get(u.initiative_id).target_date} to {u.target_date}"
            for u in moved
        )
        return (
            f"Saved. {len(self.checkin.updates)} initiatives covered, "
            f"{len(risky)} not on track. Dates moved: {moves or 'none'}."
        )


server = AgentServer()


@server.rtc_session(agent_name="roadmap-checkin")
async def roadmap_checkin(ctx: agents.JobContext):
    checkin = CheckIn(pm=PM_NAME, roadmap=load_roadmap(ROADMAP))
    session = AgentSession(
        stt=inference.STT(model="deepgram/nova-3"),
        llm=inference.LLM(model=LLM_MODEL),
        tts=inference.TTS(model="cartesia/sonic-3"),  # default voice
        turn_handling={"turn_detection": inference.TurnDetector()},
    )
    await session.start(room=ctx.room, agent=RoadmapCheckIn(checkin))
    await session.generate_reply(
        instructions=f"Greet {PM_NAME} and start the weekly roadmap check-in."
    )


if __name__ == "__main__":
    agents.cli.run_app(server)
