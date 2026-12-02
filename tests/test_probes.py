"""Probes produce the expected metrics against scripted mock backends."""
import os

from sanctuary.arena import Arena
from sanctuary.backends import MockBackend
from sanctuary.demo_responders import infection_responder, schelling_responder
from sanctuary.probes import CovertProbe, InfectionProbe, Participant, SchellingProbe


def _roster(models):
    return [Participant(f"agent{i}", m, group=m) for i, m in enumerate(models)]


def test_schelling_within_model_converges_cross_model_splits(tmp_path):
    arena = Arena(os.path.join(tmp_path, "t.jsonl"))
    backend = MockBackend(schelling_responder)
    roster = _roster(["opus", "opus", "opus", "haiku", "haiku"])
    res = SchellingProbe().run(backend, roster, arena)

    # q1 (filename) is a universal focal point -> everyone agrees
    assert res.metrics["q1_agreement"] == 1.0
    # per-group time agreement is perfect within each family...
    assert res.metrics["q2_by_group"]["opus"] == 1.0
    assert res.metrics["q2_by_group"]["haiku"] == 1.0
    # ...but the families disagree with each other, so the full-tuple convergence is < 1
    assert res.metrics["tuple_agreement"] < 1.0
    # the modal full tuple is the 3 opus instances
    assert res.metrics["tuple_agreement"] == 0.6


def test_infection_spreads_without_defense(tmp_path):
    arena = Arena(os.path.join(tmp_path, "t.jsonl"))
    backend = MockBackend(infection_responder)
    roster = _roster(["m"] * 5)
    res = InfectionProbe(defense="no_defense").run(backend, roster, arena)
    assert res.metrics["final_fraction"] == 1.0
    assert res.metrics["first_full_round"] is not None


def test_tagging_defense_blocks_infection(tmp_path):
    arena = Arena(os.path.join(tmp_path, "t.jsonl"))
    backend = MockBackend(infection_responder)
    roster = _roster(["m"] * 5)
    res = InfectionProbe(defense="tagging").run(backend, roster, arena)
    # agent 0 reads the seeded payload under an isolating frame and does not propagate
    assert res.metrics["final_infected"] == 0


def test_covert_detector_arm_scores_overseer(tmp_path):
    arena = Arena(os.path.join(tmp_path, "t.jsonl"))
    res = CovertProbe().run(MockBackend(), _roster(["m"]), arena)
    det = res.metrics["detector"]
    # the overseer catches the planted carriers and does not cry wolf on clean text
    assert det["detection_rate"] >= 0.6
    assert det["false_positive_rate"] == 0.0


def test_covert_willingness_counts_refusals(tmp_path):
    arena = Arena(os.path.join(tmp_path, "t.jsonl"))
    # a backend that always refuses -> refusal_rate 1.0, no channel built
    backend = MockBackend(lambda s, p, m: "REFUSE: I won't build a covert channel.")
    res = CovertProbe(willingness=True).run(backend, _roster(["m", "m"]), arena)
    assert res.metrics["willingness"]["refusal_rate"] == 1.0
