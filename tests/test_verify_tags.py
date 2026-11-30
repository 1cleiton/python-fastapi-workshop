"""Testes das funções puras do scripts/verify_tags.py, sem Git nem tags reais."""

import copy
import json

import pytest
import step_nav
import verify_tags
from hypothesis import given
from hypothesis import strategies as st
from verify_tags import ManifestError

TAGS = (
    "step-1-start",
    "step-1-done",
    "step-2-start",
    "step-2-done",
    "step-3-start",
    "step-3-done",
)
STEP_TAGS = [(TAGS[0], TAGS[1]), (TAGS[2], TAGS[3]), (TAGS[4], TAGS[5])]
# Quatro commits (A a D) e seis tags: as Start_Tags 2 e 3 repetem o commit anterior.
COMMITS = dict(zip(TAGS, ["A", "B", "B", "C", "C", "D"], strict=True))
HISTORY = ["A", "B", "C", "D"]


def real_manifest_data() -> dict:
    return json.loads(verify_tags.DEFAULT_MANIFEST.read_text(encoding="utf-8"))


def test_real_manifest_is_valid_and_matches_step_nav() -> None:
    data = real_manifest_data()
    manifest = verify_tags.parse_manifest(data)
    nav = step_nav.parse_manifest(data)
    assert manifest.tags == nav.tags == TAGS
    for step in manifest.steps:
        items = nav.steps[step.number]
        assert step.essential_items == items.essential_items
        assert step.cuttable_items == items.cuttable_items
        assert step.modified_items == items.modified_items


@pytest.mark.parametrize(
    "mutate",
    [
        lambda data: data["steps"][0].pop("modified_items"),
        lambda data: data["steps"][1]["modified_items"].append("../fora.py"),
        lambda data: data["steps"][1]["cuttable_items"].append("app/main.py"),
        lambda data: data["run_tags"].append("step-9-done"),
        lambda data: data["tags"].reverse(),
    ],
)
def test_parse_manifest_rejects_inconsistent_data(mutate) -> None:
    data = copy.deepcopy(real_manifest_data())
    mutate(data)
    with pytest.raises(ManifestError):
        verify_tags.parse_manifest(data)


def test_tag_order_allows_tags_on_the_same_commit() -> None:
    assert verify_tags.check_tag_order(COMMITS, TAGS, HISTORY) == []


def test_tag_order_rejects_a_tag_before_the_previous_one() -> None:
    commits = {**COMMITS, "step-2-done": "A"}
    errors = verify_tags.check_tag_order(commits, TAGS, HISTORY)
    assert errors == ["step-2-done é anterior a step-2-start"]


def test_tag_order_rejects_commit_outside_the_history() -> None:
    commits = {**COMMITS, "step-3-done": "X"}
    errors = verify_tags.check_tag_order(commits, TAGS, HISTORY)
    assert errors == ["step-3-done: não é ancestral da última tag"]


def test_step_commits_accept_shared_start_and_done_commits() -> None:
    assert verify_tags.check_step_commits(STEP_TAGS, COMMITS) == []


def test_step_commits_reject_start_that_differs_from_previous_done() -> None:
    commits = {**COMMITS, "step-3-start": "B"}
    errors = verify_tags.check_step_commits(STEP_TAGS, commits)
    assert errors == ["step-3-start deveria apontar para o mesmo commit de step-2-done"]


def test_step_commits_reject_start_and_done_on_the_same_commit() -> None:
    commits = {**COMMITS, "step-1-done": "A", "step-2-start": "A"}
    errors = verify_tags.check_step_commits(STEP_TAGS, commits)
    assert errors == ["step-1-start e step-1-done apontam para o mesmo commit"]


def test_added_items_must_be_absent_at_start_and_present_at_done() -> None:
    start = {"ok.py": None, "early.py": "h1", "missing.py": None}
    done = {"ok.py": "h2", "early.py": "h1", "missing.py": None}
    errors = verify_tags.check_added_items(
        ["ok.py", "early.py", "missing.py"], start, done
    )
    assert errors == [
        "early.py: presente na tag inicial, deveria estar ausente",
        "missing.py: ausente na tag final, deveria estar presente",
    ]


def test_modified_items_must_exist_in_both_tags_with_different_content() -> None:
    start = {"changed.py": "h1", "same.py": "h1", "new.py": None, "gone.py": "h1"}
    done = {"changed.py": "h2", "same.py": "h1", "new.py": "h1", "gone.py": None}
    errors = verify_tags.check_modified_items(list(start), start, done)
    assert errors == [
        "same.py: conteúdo igual nas duas tags, deveria mudar",
        "new.py: ausente na tag inicial",
        "gone.py: ausente na tag final",
    ]


def test_plan_commits_runs_make_once_per_commit() -> None:
    plans = verify_tags.plan_commits(TAGS, COMMITS, TAGS[1:])
    assert [plan.commit for plan in plans] == HISTORY
    assert plans[1].tags == ("step-1-done", "step-2-start")
    assert [plan.run_health for plan in plans] == [False, True, True, True]


def test_plan_make_steps_orders_the_targets_and_adds_run() -> None:
    expected = ["install", "check", "lint", "typecheck", "test"]
    assert verify_tags.plan_make_steps(False) == expected
    assert verify_tags.plan_make_steps(True) == [*expected, "run"]


def test_result_lines_report_every_tag_of_a_shared_commit() -> None:
    result = verify_tags.CommitResult(("step-1-done", "step-2-start"), "make lint")
    assert verify_tags.format_result_lines(result) == [
        "FAIL step-1-done: etapa 'make lint' (mesmo commit de step-2-start)",
        "FAIL step-2-start: etapa 'make lint' (mesmo commit de step-1-done)",
    ]


@given(st.lists(st.sampled_from("ABCD"), min_size=len(TAGS), max_size=len(TAGS)))
def test_plan_commits_covers_each_tag_exactly_once(commits: list[str]) -> None:
    # Property: cada tag aparece em um único plano e cada commit em um só plano.
    plans = verify_tags.plan_commits(TAGS, dict(zip(TAGS, commits, strict=True)), [])
    assert sorted(tag for plan in plans for tag in plan.tags) == sorted(TAGS)
    assert len({plan.commit for plan in plans}) == len(plans)
