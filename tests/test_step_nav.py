"""Testes do scripts/step_nav.py: funções puras e fluxo em um repositório temporário."""

import ast
import json
import subprocess
from collections.abc import Sequence
from pathlib import Path

import pytest
import step_nav
from step_nav import Manifest, StepItems, UsageError

TAGS = (
    "step-1-start",
    "step-1-done",
    "step-2-start",
    "step-2-done",
    "step-3-start",
    "step-3-done",
)

MANIFEST_DATA = {
    "tags": list(TAGS),
    "run_tags": list(TAGS[1:]),
    "steps": [
        {
            "step": 1,
            "essential_items": ["app/one.py"],
            "cuttable_items": ["tests/test_one_b.py", "tests/test_one.py"],
            "modified_items": [],
        },
        {
            "step": 2,
            "essential_items": ["app/two.py"],
            "cuttable_items": ["tests/test_two.py"],
            "modified_items": ["README.md"],
        },
        {
            "step": 3,
            "essential_items": ["app/three.py"],
            "cuttable_items": ["tests/test_three_b.py", "tests/test_three_a.py"],
            "modified_items": [],
        },
    ],
}

# Commits distintos de cada tag, como o Git devolveria (B e C têm duas tags).
COMMITS = {
    "step-1-start": "aaa",
    "step-1-done": "bbb",
    "step-2-start": "bbb",
    "step-2-done": "ccc",
    "step-3-start": "ccc",
    "step-3-done": "ddd",
}


def sample_manifest() -> Manifest:
    return step_nav.parse_manifest(MANIFEST_DATA)


# --- Repositório temporário -------------------------------------------------


def git(repo: Path, *args: str) -> str:
    done = subprocess.run(
        [
            "git",
            "-C",
            str(repo),
            "-c",
            "user.name=Test",
            "-c",
            "user.email=test@example.com",
            "-c",
            "commit.gpgsign=false",
            *args,
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    return done.stdout.strip()


def write(repo: Path, relative: str, content: str) -> None:
    path = repo / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def commit(repo: Path, message: str, tags: Sequence[str]) -> None:
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", message)
    for tag in tags:
        git(repo, "tag", tag)


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """Histórico linear A-B-C-D com as seis tags (B e C têm duas tags)."""
    git(tmp_path, "init", "-q", "-b", "main")
    write(tmp_path, "scripts/tags_manifest.json", json.dumps(MANIFEST_DATA))
    write(tmp_path, "README.md", "base\n")
    commit(tmp_path, "scaffold", ["step-1-start"])
    write(tmp_path, "app/one.py", "one\n")
    write(tmp_path, "tests/test_one.py", "test one\n")
    write(tmp_path, "tests/test_one_b.py", "test one b\n")
    commit(tmp_path, "step 1", ["step-1-done", "step-2-start"])
    write(tmp_path, "app/two.py", "two\n")
    write(tmp_path, "tests/test_two.py", "test two\n")
    write(tmp_path, "README.md", "base 2\n")
    commit(tmp_path, "step 2", ["step-2-done", "step-3-start"])
    write(tmp_path, "app/three.py", "three\n")
    write(tmp_path, "tests/test_three_a.py", "test three a\n")
    write(tmp_path, "tests/test_three_b.py", "test three b\n")
    commit(tmp_path, "step 3", ["step-3-done"])
    return tmp_path


def run(repo: Path, *argv: str) -> int:
    return step_nav.main(list(argv), repo=repo)


def head_tags(repo: Path) -> set[str]:
    return set(git(repo, "tag", "--points-at", "HEAD").split()) & set(TAGS)


# --- Posição, próxima e anterior (funções puras) ----------------------------


def test_current_tags_with_one_tag_at_head() -> None:
    assert step_nav.current_tags(["step-3-done", "other"], TAGS) == ["step-3-done"]


def test_current_tags_with_two_tags_follow_manifest_order() -> None:
    result = step_nav.current_tags(["step-2-start", "step-1-done"], TAGS)

    assert result == ["step-1-done", "step-2-start"]


def test_current_tags_outside_the_tags_is_empty() -> None:
    assert step_nav.current_tags(["v1.0"], TAGS) == []


@pytest.mark.parametrize(
    ("current", "direction", "expected"),
    [
        (["step-1-start"], "next", "step-1-done"),
        (["step-1-done", "step-2-start"], "next", "step-2-done"),
        (["step-1-done", "step-2-start"], "prev", "step-1-start"),
        (["step-2-done", "step-3-start"], "next", "step-3-done"),
        (["step-2-done", "step-3-start"], "prev", "step-2-start"),
        (["step-3-done"], "prev", "step-3-start"),
        (["step-3-done"], "next", None),
        (["step-1-start"], "prev", None),
    ],
)
def test_neighbor_tag_skips_tags_on_the_same_commit(
    current: list[str], direction: step_nav.Direction, expected: str | None
) -> None:
    assert step_nav.neighbor_tag(TAGS, COMMITS, current, direction) == expected


def test_neighbor_tag_ignores_tags_missing_in_the_repository() -> None:
    commits = {t: c for t, c in COMMITS.items() if t != "step-2-done"}

    result = step_nav.neighbor_tag(TAGS, commits, ["step-1-done"], "next")

    assert result == "step-3-start"


# --- Validação de N e FILE --------------------------------------------------


@pytest.mark.parametrize("raw", [None, "", " ", "0", "4", "-1", "x", "1.5", "²"])
def test_parse_step_number_rejects_invalid_values(raw: str | None) -> None:
    with pytest.raises(UsageError, match="make start N=2"):
        step_nav.parse_step_number(raw, "start")


@pytest.mark.parametrize(("raw", "expected"), [("1", 1), (" 2 ", 2), ("3", 3)])
def test_parse_step_number_accepts_one_to_three(raw: str, expected: int) -> None:
    assert step_nav.parse_step_number(raw, "done") == expected


def test_resolve_cuttable_rejects_file_outside_the_cuttables() -> None:
    with pytest.raises(UsageError, match="não é cortável"):
        step_nav.resolve_cuttable(sample_manifest(), 1, "app/one.py")


def test_resolve_cuttable_rejects_cuttable_of_another_step() -> None:
    with pytest.raises(UsageError):
        step_nav.resolve_cuttable(sample_manifest(), 1, "tests/test_two.py")


def test_resolve_cuttable_requires_file() -> None:
    with pytest.raises(UsageError, match="FILE ausente"):
        step_nav.resolve_cuttable(sample_manifest(), 1, None)


def test_resolve_cuttable_normalizes_the_path() -> None:
    result = step_nav.resolve_cuttable(sample_manifest(), 1, ".\\tests\\test_one.py")

    assert result == "tests/test_one.py"


# --- Manifest ---------------------------------------------------------------


def test_parse_manifest_keeps_the_order_of_the_cuttables() -> None:
    manifest = sample_manifest()

    assert manifest.tags == TAGS
    assert manifest.steps[1].cuttable_items == (
        "tests/test_one_b.py",
        "tests/test_one.py",
    )
    assert manifest.steps[3].cuttable_items == (
        "tests/test_three_b.py",
        "tests/test_three_a.py",
    )


def test_parse_manifest_accepts_steps_indexed_by_number() -> None:
    data = {
        "tags": list(TAGS),
        "steps": {"1": {"essential_items": ["a"], "cuttable_items": ["b"]}},
    }

    manifest = step_nav.parse_manifest(data)

    assert manifest.steps[1] == StepItems(1, ("a",), ("b",), ())


@pytest.mark.parametrize(
    "data",
    [[], {"tags": [], "steps": []}, {"tags": ["a"]}, {"tags": ["a"], "steps": [{}]}],
)
def test_parse_manifest_rejects_malformed_data(data: object) -> None:
    with pytest.raises(step_nav.ManifestError):
        step_nav.parse_manifest(data)


def test_main_reports_missing_manifest(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(tmp_path, "steps") == step_nav.EXIT_FAILURE
    assert "Manifest não encontrado" in capsys.readouterr().err


# --- Fluxo completo com Git -------------------------------------------------


def test_steps_marks_both_tags_of_a_shared_commit(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    git(repo, "checkout", "-q", "step-2-start")

    assert run(repo, "steps") == 0

    lines = capsys.readouterr().out.splitlines()
    marked = [line.split()[1] for line in lines if line.startswith("->")]
    assert marked == ["step-1-done", "step-2-start"]
    assert len(lines) == len(TAGS)


def test_steps_warns_when_head_is_outside_the_tags(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    git(repo, "checkout", "-q", "step-3-done")
    git(repo, "commit", "-q", "--allow-empty", "-m", "docs")

    assert run(repo, "steps") == 0

    out = capsys.readouterr().out
    assert "->" not in out
    assert "fora das tags" in out


@pytest.fixture
def empty_repo(tmp_path: Path) -> Path:
    """Repositório recém-criado: sem commits e sem tags, só com o Manifest."""
    git(tmp_path, "init", "-q", "-b", "main")
    write(tmp_path, "scripts/tags_manifest.json", json.dumps(MANIFEST_DATA))
    return tmp_path


@pytest.mark.parametrize("argv", [("steps",), ("next",), ("prev",), ("diff", "1")])
def test_commands_explain_a_repository_without_commits_or_tags(
    empty_repo: Path, capsys: pytest.CaptureFixture[str], argv: tuple[str, ...]
) -> None:
    code = run(empty_repo, *argv)

    captured = capsys.readouterr()
    text = captured.out + captured.err
    assert code in (0, step_nav.EXIT_FAILURE)
    assert "malformed" not in text
    assert "Traceback" not in text
    assert text.strip()


def test_steps_says_that_no_tag_exists_yet(
    empty_repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(empty_repo, "steps") == 0

    out = capsys.readouterr().out
    assert "Nenhuma tag das Steps existe" in out
    assert "sem commits" in out


@pytest.mark.parametrize(
    "argv", [("start", "1"), ("done", "2"), ("cut", "1", "tests/test_one.py")]
)
def test_switch_and_cut_say_that_the_tag_is_missing(
    empty_repo: Path, capsys: pytest.CaptureFixture[str], argv: tuple[str, ...]
) -> None:
    assert run(empty_repo, *argv) == step_nav.EXIT_FAILURE

    assert "Tag ausente neste repositório" in capsys.readouterr().err


def test_cuttables_works_without_commits_or_tags(
    empty_repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(empty_repo, "cuttables", "1") == 0

    assert "tests/test_one.py" in capsys.readouterr().out


def test_start_and_done_check_out_the_tags(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(repo, "done", "2") == 0
    assert head_tags(repo) == {"step-2-done", "step-3-start"}
    assert "Agora em step-2-done" in capsys.readouterr().out

    assert run(repo, "start", "1") == 0
    assert head_tags(repo) == {"step-1-start"}
    assert not (repo / "app").exists()


def test_next_and_prev_walk_through_all_tags(repo: Path) -> None:
    git(repo, "checkout", "-q", "step-1-start")
    forward = []
    for _ in range(3):
        assert run(repo, "next") == 0
        forward.append(head_tags(repo))
    backward = []
    for _ in range(3):
        assert run(repo, "prev") == 0
        backward.append(head_tags(repo))

    assert forward == [
        {"step-1-done", "step-2-start"},
        {"step-2-done", "step-3-start"},
        {"step-3-done"},
    ]
    assert backward == [
        {"step-2-done", "step-3-start"},
        {"step-1-done", "step-2-start"},
        {"step-1-start"},
    ]


def test_next_at_the_last_tag_changes_nothing(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    before = git(repo, "rev-parse", "HEAD")

    assert run(repo, "next") == 0

    assert git(repo, "rev-parse", "HEAD") == before
    assert "Não há tag depois de step-3-done" in capsys.readouterr().out


def test_prev_at_the_first_tag_changes_nothing(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    git(repo, "checkout", "-q", "step-1-start")
    before = git(repo, "rev-parse", "HEAD")

    assert run(repo, "prev") == 0

    assert git(repo, "rev-parse", "HEAD") == before
    assert "Não há tag antes de step-1-start" in capsys.readouterr().out


def test_next_fails_when_head_is_outside_the_tags(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    git(repo, "commit", "-q", "--allow-empty", "-m", "docs")

    assert run(repo, "next") == step_nav.EXIT_FAILURE
    assert "make start N=1" in capsys.readouterr().err


def test_switch_is_refused_with_tracked_changes(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    write(repo, "README.md", "edited\n")
    before = git(repo, "rev-parse", "HEAD")

    assert run(repo, "prev") == step_nav.EXIT_FAILURE

    assert git(repo, "rev-parse", "HEAD") == before
    assert (repo / "README.md").read_text(encoding="utf-8") == "edited\n"
    assert "git stash push -u -m" in capsys.readouterr().err


def test_git_refusal_for_colliding_untracked_file_is_relayed(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    git(repo, "checkout", "-q", "step-1-start")
    write(repo, "app/one.py", "mine\n")

    assert run(repo, "done", "1") == step_nav.EXIT_FAILURE

    err = capsys.readouterr().err
    assert "app/one.py" in err
    assert "git stash push -u -m" in err
    assert (repo / "app/one.py").read_text(encoding="utf-8") == "mine\n"
    assert head_tags(repo) == {"step-1-start"}


def test_diff_shows_the_changes_of_the_step(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(repo, "diff", "1") == 0

    out = capsys.readouterr().out
    assert "app/one.py" in out
    assert "+one" in out


def test_cuttables_lists_the_manifest_items(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(repo, "cuttables", "3") == 0

    out = capsys.readouterr().out
    assert out.index("tests/test_three_b.py") < out.index("tests/test_three_a.py")


def test_cut_brings_one_file_from_the_done_tag(repo: Path) -> None:
    git(repo, "checkout", "-q", "step-1-start")

    assert run(repo, "cut", "1", "tests/test_one.py") == 0

    assert (repo / "tests/test_one.py").read_text(encoding="utf-8") == "test one\n"
    assert not (repo / "tests/test_one_b.py").exists()


def test_cut_refuses_file_outside_the_cuttables(repo: Path) -> None:
    git(repo, "checkout", "-q", "step-1-start")

    assert run(repo, "cut", "1", "app/one.py") == step_nav.EXIT_USAGE

    assert not (repo / "app/one.py").exists()


def test_cut_does_not_overwrite_a_different_local_file(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    git(repo, "checkout", "-q", "step-1-start")
    write(repo, "tests/test_one.py", "local\n")

    assert run(repo, "cut", "1", "tests/test_one.py") == step_nav.EXIT_FAILURE

    assert (repo / "tests/test_one.py").read_text(encoding="utf-8") == "local\n"
    assert "Nada foi alterado" in capsys.readouterr().err


def test_cutall_brings_the_files_in_manifest_order(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    git(repo, "checkout", "-q", "step-3-start")

    assert run(repo, "cutall", "3") == 0

    out = capsys.readouterr().out
    assert out.index("tests/test_three_b.py") < out.index("tests/test_three_a.py")
    assert (repo / "tests/test_three_a.py").is_file()
    assert (repo / "tests/test_three_b.py").is_file()


@pytest.mark.parametrize("command", ["start", "done", "diff", "cuttables", "cutall"])
def test_commands_need_a_valid_step_number(
    repo: Path, capsys: pytest.CaptureFixture[str], command: str
) -> None:
    assert run(repo, command) == step_nav.EXIT_USAGE
    assert run(repo, command, "4") == step_nav.EXIT_USAGE

    assert "Exemplo: make" in capsys.readouterr().err


def test_unknown_command_prints_usage(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(repo, "explode") == step_nav.EXIT_USAGE
    assert "Comandos:" in capsys.readouterr().err


def test_script_never_runs_destructive_git_commands() -> None:
    source = Path(step_nav.__file__).read_text(encoding="utf-8")
    literals = {
        node.value
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.Constant) and isinstance(node.value, str)
    }

    assert not literals & {"reset", "clean", "--force", "-f", "--hard"}
