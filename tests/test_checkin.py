import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import pytest

from checkin import CheckIn, Update, load_roadmap

ROADMAP = load_roadmap(Path(__file__).resolve().parent.parent / "data" / "roadmap.json")


def make():
    return CheckIn(pm="Priya", roadmap=ROADMAP)


def test_only_own_initiatives():
    assert [i.id for i in make().initiatives()] == ["INIT-101", "INIT-102", "INIT-103"]


def test_clean_update_has_no_flags():
    c = make()
    assert (
        c.record(Update("INIT-101", "on_track", "Wizard step 3 shipped", "2027-02-14"))
        == []
    )


def test_at_risk_without_date_move_is_flagged():
    flags = make().record(
        Update(
            "INIT-102", "at_risk", "Trace ingest is slow", "2027-03-06", blocker="infra"
        )
    )
    assert any("did not move" in f for f in flags)


def test_at_risk_without_blocker_is_flagged():
    flags = make().record(Update("INIT-102", "at_risk", "Slipping", "2027-03-20"))
    assert any("blocker" in f for f in flags)


def test_unowned_decision_is_flagged():
    flags = make().record(
        Update(
            "INIT-101", "on_track", "ok", "2027-02-14", decision_needed="Cut SMS step?"
        )
    )
    assert any("who decides" in f for f in flags)


def test_unknown_initiative_rejected():
    with pytest.raises(KeyError):
        make().record(Update("INIT-201", "on_track", "x", "2027-02-28"))  # Marco's


def test_rollup(tmp_path):
    c = make()
    c.record(Update("INIT-101", "on_track", "Step 3 shipped", "2027-02-14"))
    c.record(Update("INIT-102", "on_track", "Design review done", "2027-03-06"))
    c.record(
        Update(
            "INIT-103",
            "off_track",
            "Billing API change",
            "2027-02-21",
            blocker="Billing API v3 not ready",
            decision_needed="Ship email-only alerts first?",
            decision_owner="Head of Product",
        )
    )
    assert c.remaining() == []
    md = c.save(tmp_path, today=date(2026, 12, 1)).read_text()
    assert "~~2027-01-31~~ → 2027-02-21" in md
    assert "owner: Head of Product" in md
    assert "Still unresolved after the call\n- none" in md


@pytest.mark.parametrize(
    "owner",
    ["unknown", "TBD", "not my call", " none. ", None, "Unspecified", "Owner unknown"],
)
def test_placeholder_decision_owner_is_flagged(owner):
    flags = make().record(
        Update(
            "INIT-103",
            "off_track",
            "Billing API late",
            "2027-02-21",
            blocker="Billing API v3 not ready",
            decision_needed="Ship email-only alerts first?",
            decision_owner=owner,
        )
    )
    assert any("who decides" in f for f in flags)


def test_placeholder_blocker_is_flagged():
    flags = make().record(
        Update("INIT-102", "at_risk", "Slipping", "2027-03-20", blocker="unknown")
    )
    assert any("blocker" in f for f in flags)


def test_real_owner_names_are_not_placeholders():
    from checkin import given

    for owner in ["Head of Product", "Nadia", "Finance lead", "Noah"]:
        assert given(owner)


def test_follow_up_keeps_earlier_fields():
    c = make()
    c.record(
        Update(
            "INIT-103",
            "off_track",
            "Billing API late",
            "2027-02-21",
            blocker="Billing API v3 not ready",
            decision_needed="Ship email-only alerts first?",
        )
    )
    # The "who decides" follow-up re-sends only the owner.
    flags = c.record(
        Update(
            "INIT-103", "off_track", "", "2027-02-21", decision_owner="Head of Product"
        )
    )
    u = c.updates["INIT-103"]
    assert u.blocker == "Billing API v3 not ready"
    assert u.decision_needed == "Ship email-only alerts first?"
    assert u.what_changed == "Billing API late"
    assert flags == []
