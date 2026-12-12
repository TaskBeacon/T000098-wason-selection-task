from collections import Counter
from importlib import import_module
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

from src.utils import classify_selection, summarize_trials, validate_item_spec


CONFIG = yaml.safe_load((Path(__file__).resolve().parents[1] / "config/config.yaml").read_text("utf8"))
TASK = CONFIG["task"]


def test_items_preserve_the_falsifying_pair():
    items = [validate_item_spec(name, TASK["item_specs"][name]) for name in TASK["conditions"]]
    assert Counter(item["condition_family"] for item in items) == {"abstract": 2, "social_contract": 2}
    for item in items:
        assert [item["cards"][n - 1]["role"] for n in item["correct_cards"]] == ["P", "not_Q"]
        with pytest.raises(ValueError):
            validate_item_spec("invalid", dict(item, correct_cards=[1, 3]))


def test_selection_categories_are_order_independent():
    for cards, category in [([4, 1, 4], "normative_P_not_Q"), ([3, 1], "matching_P_Q"),
                            ([1], "P_only"), ([], "no_cards"), ([2, 4], "other")]:
        result = classify_selection(cards, [1, 4])
        assert result["response_category"] == category
        assert result["response_correct"] == (set(cards) == {1, 4})


@pytest.mark.parametrize("keys, category, submitted", [
    (["4", "1", "return"], "normative_P_not_Q", True),
    (["1", "4", None], "timeout", False),
    (["1", "4", "4", "1", "1"], "step_limit", False),
    (["1", "2", "3", "4"], "other", True),
    (["return"], "no_cards", True),
])
def test_scoring_requires_submission(monkeypatch, keys, category, submitted):
    trial = import_module("src.run_trial")
    answers = iter(keys)

    class Unit:
        def __init__(self, *args, **kwargs):
            pass

        def add_stim(self, *args):
            return self

        def show(self, **kwargs):
            return self

        def capture_response(self, **kwargs):
            self.key = next(answers)
            return self

        def get_state(self, field, default):
            return {"response": self.key, "rt": 0.2 if self.key else None}.get(field, default)

        def to_dict(self, data):
            pass

    monkeypatch.setattr(trial, "StimUnit", Unit)
    monkeypatch.setattr(trial, "set_trial_context", lambda *a, **k: None)
    monkeypatch.setattr(trial, "next_trial_id", lambda: 1)
    settings = SimpleNamespace(**TASK, **CONFIG["timing"], triggers=CONFIG["triggers"]["map"])
    bank = SimpleNamespace(get=lambda name: name, get_and_format=lambda *a, **k: SimpleNamespace())
    row = trial.run_trial(None, None, settings, TASK["conditions"][0], bank, None)
    assert row["submitted"] is submitted
    assert row["timed_out"] == (category == "timeout")
    assert row["response_category"] == category
    assert (row["response_rt"] is not None) == submitted
    assert row["decision_count"] == len(keys)
    assert summarize_trials([row])["n_correct"] == int(category == "normative_P_not_Q")
