"""Check-in logic: no LiveKit dependency, so it can be unit-tested offline.

The voice agent in agent.py is a thin layer over this module.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import date
from pathlib import Path

STATUSES = ("on_track", "at_risk", "off_track")

# Values an LLM fills in to satisfy a field without an actual answer ("unknown",
# "Unspecified", "TBD", ...). Treat them as missing so the "who decides" and
# "what is in the way" checks still fire. Exact matches for short tokens,
# substrings for phrases, since the model keeps inventing new spellings.
PLACEHOLDER_EXACT = {
    "",
    "?",
    "-",
    "na",
    "n/a",
    "none",
    "nobody",
    "no one",
    "tba",
    "tbc",
}
PLACEHOLDER_PARTS = (
    "unknown",
    "unspecified",
    "not specified",
    "tbd",
    "to be determined",
    "undecided",
    "unassigned",
    "unclear",
    "not sure",
    "unsure",
    "don't know",
    "do not know",
    "not my call",
    "no owner",
    "not provided",
    "not given",
)


def given(value: str | None) -> bool:
    """True if the PM actually supplied this answer."""
    v = (value or "").strip().strip(".").lower()
    return v not in PLACEHOLDER_EXACT and not any(p in v for p in PLACEHOLDER_PARTS)


@dataclass
class Initiative:
    id: str
    name: str
    owner: str
    status: str
    target_date: str
    goal_metric: str


@dataclass
class Update:
    initiative_id: str
    status: str
    what_changed: str
    target_date: str
    blocker: str = ""
    decision_needed: str = ""
    decision_owner: str = ""


@dataclass
class CheckIn:
    pm: str
    roadmap: dict
    updates: dict[str, Update] = field(default_factory=dict)

    # ---- roadmap access -------------------------------------------------
    def initiatives(self) -> list[Initiative]:
        return [
            Initiative(**i)
            for i in self.roadmap["initiatives"]
            if i["owner"].lower() == self.pm.lower()
        ]

    def get(self, initiative_id: str) -> Initiative:
        for i in self.initiatives():
            if i.id.upper() == initiative_id.upper():
                return i
        raise KeyError(f"{initiative_id} is not one of {self.pm}'s initiatives")

    def remaining(self) -> list[Initiative]:
        return [i for i in self.initiatives() if i.id not in self.updates]

    # ---- the "keep the roadmap honest" checks ----------------------------
    def drift_flags(self, u: Update) -> list[str]:
        """Return questions the agent should push back with, if any."""
        prev = self.get(u.initiative_id)
        flags = []
        if u.status not in STATUSES:
            flags.append(f"status must be one of {', '.join(STATUSES)}")
        worsened = (
            STATUSES.index(u.status) > STATUSES.index(prev.status)
            if u.status in STATUSES
            else False
        )
        if u.status in ("at_risk", "off_track") and u.target_date == prev.target_date:
            flags.append(
                "status is at risk or off track but the target date did not move: "
                "ask whether the date still holds, and if so what makes it hold"
            )
        if u.status in ("at_risk", "off_track") and not given(u.blocker):
            flags.append(
                "no blocker given for an at-risk or off-track initiative: ask what is in the way"
            )
        if given(u.decision_needed) and not given(u.decision_owner):
            flags.append("a decision is needed but nobody owns it: ask who decides")
        if worsened and not u.what_changed:
            flags.append(
                "status got worse but nothing is recorded as changed: ask what happened"
            )
        return flags

    def record(self, u: Update) -> list[str]:
        self.get(u.initiative_id)  # raises if unknown
        u.initiative_id = u.initiative_id.upper()
        prev = self.updates.get(u.initiative_id)
        if prev:
            # A follow-up answer often re-sends only the field it was about, so
            # keep what was already recorded instead of blanking it.
            for f in ("what_changed", "blocker", "decision_needed", "decision_owner"):
                if not given(getattr(u, f)) and given(getattr(prev, f)):
                    setattr(u, f, getattr(prev, f))
        self.updates[u.initiative_id] = u
        return self.drift_flags(u)

    # ---- outputs ----------------------------------------------------------
    def render_markdown(self, today: date | None = None) -> str:
        today = today or date.today()
        lines = [
            f"# Roadmap check-in: {self.pm}, {today.isoformat()}",
            f"_Team: {self.roadmap['team']} · {self.roadmap['quarter']} · replaces the weekly roadmap review for this PM_",
            "",
            "| Initiative | Was | Now | Target date | What changed |",
            "|---|---|---|---|---|",
        ]
        decisions, moved = [], []
        for i in self.initiatives():
            u = self.updates.get(i.id)
            if not u:
                lines.append(
                    f"| {i.id} {i.name} | {i.status} | _no update_ | {i.target_date} | |"
                )
                continue
            date_cell = (
                u.target_date
                if u.target_date == i.target_date
                else f"~~{i.target_date}~~ → {u.target_date}"
            )
            if u.target_date != i.target_date:
                moved.append(f"- {i.id} {i.name}: {i.target_date} → {u.target_date}")
            lines.append(
                f"| {i.id} {i.name} | {i.status} | **{u.status}** | {date_cell} | {u.what_changed} |"
            )
            if u.decision_needed:
                decisions.append(
                    f"- **{i.id}**: {u.decision_needed} (owner: {u.decision_owner if given(u.decision_owner) else 'UNOWNED'})"
                )
            if u.blocker:
                decisions.append(f"- {i.id} blocker: {u.blocker}")
        lines += ["", "## Dates that moved", *(moved or ["- none"])]
        lines += ["", "## Decisions and blockers", *(decisions or ["- none"])]
        flagged = [(k, self.drift_flags(u)) for k, u in self.updates.items()]
        open_flags = [f"- {k}: {f}" for k, fl in flagged for f in fl]
        lines += ["", "## Still unresolved after the call", *(open_flags or ["- none"])]
        return "\n".join(lines) + "\n"

    def save(self, out_dir: Path, today: date | None = None) -> Path:
        today = today or date.today()
        out_dir.mkdir(parents=True, exist_ok=True)
        stem = f"checkin-{self.pm.lower()}-{today.isoformat()}"
        md = out_dir / f"{stem}.md"
        md.write_text(self.render_markdown(today))
        (out_dir / f"{stem}.json").write_text(
            json.dumps({k: asdict(v) for k, v in self.updates.items()}, indent=2)
        )
        return md


def load_roadmap(path: Path) -> dict:
    return json.loads(path.read_text())
