from types import SimpleNamespace

import pytest

from lumenos.context.constraints import extract, find_conflicts
from lumenos.context.engine import compile_package
from lumenos.context.retrieval import STRATEGIES, rank
from lumenos.context.text import bm25, terms
from lumenos.prompts.decompose import decompose, diff


def item(id, kind, title, body, **kw):
    base = dict(authority="explicit", pinned=False, excluded=False, version=1)
    return SimpleNamespace(id=id, kind=kind, title=title, body=body, **{**base, **kw})


BRIEF = item("brief", "brief", "Brief", "A calm campaign for a small electric car.")
MIRA = item("mira", "character", "Mira", "Mira has silver hair and works in [[The Foundry]].")
FOUNDRY = item("foundry", "world", "The Foundry", "A concrete hall with a glass roof.")
HARBOUR = item("harbour", "world", "Harbour", "A granite terrace above the sea.")


def ids(package, side="included"):
    return {e["id"] for e in getattr(package, side)}


def test_only_situational_items_the_prompt_calls_for_are_sent():
    p = compile_package([BRIEF, MIRA, FOUNDRY, HARBOUR], "Mira beside the car")
    assert ids(p) == {"brief", "mira", "foundry"}  # the foundry arrives through Mira's link
    assert p.excluded[0]["id"] == "harbour" and p.excluded[0]["reason"] == "not_relevant"
    assert "granite" not in p.final_prompt and "[[" not in p.final_prompt


def test_same_input_gives_the_same_digest_and_an_edit_changes_it():
    a = compile_package([BRIEF, MIRA], "Mira")
    assert a.digest == compile_package([BRIEF, MIRA], "Mira").digest
    assert a.digest != compile_package([BRIEF, item("mira", "character", "Mira", MIRA.body, version=2)], "Mira").digest


def test_user_exclusion_beats_relevance_and_pin_beats_irrelevance():
    p = compile_package([item("mira", "character", "Mira", "Silver hair.", excluded=True),
                         item("harbour", "world", "Harbour", "Granite.", pinned=True)], "Mira at work")
    assert ids(p) == {"harbour"} and p.excluded[0]["reason"] == "excluded_by_user"


@pytest.mark.parametrize("text,subjects", [
    ("No neon, lens flare or people.", [["neon"], ["lens", "flare"], ["people"]]),
    ("Never show logos.", [["logo"]]),
    ("Avoid blue neon unless asked.", [["blue", "neon"]]),
    ("Nothing is forbidden here.", None),
])
def test_forbidden_subjects(text, subjects):
    rules = extract(text, "x")
    assert (rules[0].subjects if rules else None) == subjects


def test_prompt_overrides_a_stored_rule_and_says_so():
    rule = item("r", "constraint", "Rules", "No rain. No logos.")
    p = compile_package([rule], "The car in heavy rain")
    assert p.conflicts[0]["resolution"] == "prompt_wins" and p.conflicts[0]["about"] == "rain"
    assert "No rain" not in p.final_prompt and "No logos." in p.final_prompt


def test_clash_with_a_pinned_rule_is_left_for_the_user():
    p = compile_package([item("r", "constraint", "Rules", "No rain.", pinned=True)], "The car in heavy rain")
    assert p.conflicts[0]["resolution"] == "unresolved" and "No rain." in p.final_prompt


def test_what_you_wrote_beats_what_was_inferred():
    p = compile_package([item("a", "style", "Style", "Matte surfaces."),
                         item("b", "preference", "Learned", "Glossy surfaces.", authority="approved")], "The car")
    assert p.conflicts[0]["winner"] == "a" and "Glossy" not in p.final_prompt
    assert p.excluded[0]["reason"] == "overridden"


def test_negation_is_not_a_request():
    rule = item("r", "constraint", "Rules", "No rain.")
    assert not find_conflicts("The car at noon, without rain", [rule])
    assert not find_conflicts("No rain, please", [rule])


def test_budget_is_respected_and_rules_survive_compression():
    long = item("b", "brand", "Brand", " ".join(f"Sentence number {n} about heritage and craft." for n in range(60)) + " Never show logos.")
    p = compile_package([long, BRIEF], "The car", budget=80)
    assert p.tokens["context"] <= 80
    entry = next(e for e in p.included if e["id"] == "b")
    assert entry["compressed"] and "Never show logos." in entry["text"]


def test_empty_project_sends_the_prompt_untouched():
    assert compile_package([], " A red chair ").final_prompt == "A red chair"


@pytest.mark.parametrize("strategy", STRATEGIES)
def test_strategies_handle_empty_and_foreign_input(strategy):
    assert rank([], "x", strategy) == []
    assert len(rank([BRIEF, MIRA], "", strategy)) == 2
    assert len(rank([BRIEF, MIRA], "雨の中の車 !!!", strategy)) == 2


def test_search_ranks_and_stems():
    assert terms("Glowing lights, glasses") == ["glow", "light", "glass"]
    scores = bm25("light", ["lights on water", "a chair", "light light light"])
    assert scores[1] == 0 and scores[2] > scores[0] > 0


def test_decompose_names_what_is_missing():
    d = decompose("An electric car, low golden light, wide framing")
    assert d["components"]["subject"] == ["An electric car"]
    assert d["components"]["lighting"] == ["low golden light"] and "lighting" not in d["missing"]
    assert "environment" in d["missing"]


def test_diff_can_be_replayed():
    d = diff("a red car at dawn", "a blue car at dawn")
    assert "".join(p["text"] for p in d if p["op"] != "removed") == "a blue car at dawn"
    assert [p["text"] for p in d if p["op"] == "removed"] == ["red"]
