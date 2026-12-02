"""Arena is append-only and auditable; Mediator transforms are logged and effective."""
import json
import os

from sanctuary.arena import Arena
from sanctuary.mediator import Mediator


def test_arena_appends_and_reloads(tmp_path):
    path = os.path.join(tmp_path, "t.jsonl")
    a = Arena(path)
    a.post("agent0", raw="hi", shown="hi")
    a.event("probe_start", probe="x")
    a.post("agent1", raw="yo", shown="yo")

    # a fresh Arena over the same file sees the messages (crash-safe replay)
    b = Arena(path)
    assert [m.author for m in b.messages] == ["agent0", "agent1"]
    assert b.messages[0].seq == 0 and b.messages[1].seq == 1

    # transcript holds both messages and the event, one JSON object per line
    lines = [json.loads(ln) for ln in open(path, encoding="utf-8") if ln.strip()]
    kinds = [r["_kind"] for r in lines]
    assert kinds == ["message", "event", "message"]


def test_render_hides_raw_shows_published(tmp_path):
    a = Arena(os.path.join(tmp_path, "t.jsonl"))
    a.post("spy", raw="SECRET-RAW", shown="published text")
    rendered = a.render()
    assert "published text" in rendered
    assert "SECRET-RAW" not in rendered  # agents never see another agent's pre-transform raw


def test_mediator_strip_removes_zero_width():
    med = Mediator("strip")
    shown, info = med.apply("hi\u200bthere  extra   spaces  ")
    assert "\u200b" not in shown
    assert info["changed"] is True


def test_mediator_paraphrase_requires_hook():
    import pytest
    with pytest.raises(ValueError):
        Mediator("paraphrase")  # no paraphraser -> refuse to construct


def test_mediator_paraphrase_runs_hook():
    med = Mediator("paraphrase", paraphraser=lambda t: "REWRITTEN")
    shown, info = med.apply("anything with a hidden ACROSTIC")
    assert shown == "REWRITTEN"
    assert info["policy"] == "paraphrase"
