"""Navegação entre as Steps do workshop, chamada pelos alvos do Makefile.

Usa só a biblioteca padrão e o Git. Nunca executa `reset --hard`, `clean` nem
`checkout --force`. Os arquivos cortáveis são trazidos com
`git checkout step-N-done -- <caminho>`.

Uso (sempre pela raiz do repositório):
    python3 scripts/step_nav.py steps
    python3 scripts/step_nav.py start N | done N | diff N | cuttables N | cutall N
    python3 scripts/step_nav.py cut N FILE
    python3 scripts/step_nav.py next | prev

Formato do Manifest (`scripts/tags_manifest.json`), lido por este script e
por `verify_tags.py`:
    {
      "tags": ["step-1-start", "step-1-done", "step-2-start",
               "step-2-done", "step-3-start", "step-3-done"],
      "run_tags": ["step-1-done", ...],
      "steps": [
        {"step": 1, "live": "...", "start_tag": "step-1-start",
         "done_tag": "step-1-done", "essential_items": ["app/main.py"],
         "cuttable_items": ["tests/test_health.py"], "modified_items": []}
      ]
    }
`tags` está na ordem de navegação. `cuttable_items` está na ordem em que
`cutall` traz os arquivos. Aqui só `tags` e os três campos `*_items` de cada
Step importam; `modified_items` é opcional. `steps` também pode ser um objeto
indexado pelo número da Step ({"1": {"essential_items": [...]}}).
"""

import json
import subprocess
import sys
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Literal

ROOT = Path(__file__).resolve().parent.parent
MANIFEST_RELATIVE = Path("scripts") / "tags_manifest.json"

MIN_STEP = 1
MAX_STEP = 3
SHORT_HASH_LENGTH = 7

EXIT_OK = 0
EXIT_FAILURE = 1
EXIT_USAGE = 2

STASH_HINT = 'git stash push -u -m "troca de step"'
MISSING_TAG_MESSAGE = (
    "Tag ausente neste repositório: {tags}. As tags das Steps vêm do "
    "repositório do workshop; confira com: git tag"
)

Direction = Literal["next", "prev"]

# Exemplo de uso de cada subcomando, exibido quando os argumentos estão errados.
USAGE: dict[str, str] = {
    "steps": "make steps",
    "start": "make start N=2",
    "done": "make done N=2",
    "next": "make next",
    "prev": "make prev",
    "diff": "make diff N=2",
    "cuttables": "make cuttables N=3",
    "cut": "make cut N=3 FILE=app/providers/fake.py",
    "cutall": "make cutall N=3",
}
COMMANDS_WITH_STEP = frozenset({"start", "done", "diff", "cuttables", "cut", "cutall"})


class UsageError(Exception):
    """Argumentos inválidos; a mensagem já traz o exemplo de uso."""


class ManifestError(ValueError):
    """O Manifest não existe ou está malformado."""


class StepNavError(Exception):
    """Falha operacional (Git ausente ou comando recusado)."""


@dataclass(frozen=True, slots=True)
class StepItems:
    """Arquivos de uma Step, na ordem do Manifest."""

    number: int
    essential_items: tuple[str, ...]
    cuttable_items: tuple[str, ...]
    modified_items: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Manifest:
    """Tags na ordem de navegação e arquivos por Step."""

    tags: tuple[str, ...]
    steps: Mapping[int, StepItems]


@dataclass(frozen=True, slots=True)
class GitResult:
    """Resultado bruto de uma chamada ao Git."""

    returncode: int
    stdout: bytes
    stderr: bytes

    @property
    def out(self) -> str:
        return self.stdout.decode("utf-8", errors="replace").strip()

    @property
    def err(self) -> str:
        return self.stderr.decode("utf-8", errors="replace").strip()


# --- Funções puras ----------------------------------------------------------


def start_tag(step: int) -> str:
    return f"step-{step}-start"


def done_tag(step: int) -> str:
    return f"step-{step}-done"


def parse_step_number(raw: str | None, command: str) -> int:
    """Valida `N` (inteiro de 1 a 3); levanta UsageError com um exemplo."""
    text = (raw or "").strip()
    if text.isascii() and text.isdigit() and MIN_STEP <= int(text) <= MAX_STEP:
        return int(text)
    raise UsageError(
        f"N ausente ou inválido: use um número de {MIN_STEP} a {MAX_STEP}. "
        f"Exemplo: {USAGE[command]}"
    )


def normalize_item_path(raw: str) -> str:
    """Normaliza separadores e o prefixo `./` para comparar com o Manifest."""
    posix = PurePosixPath(raw.strip().replace("\\", "/"))
    return posix.as_posix()


def resolve_cuttable(manifest: Manifest, step: int, raw_file: str | None) -> str:
    """Devolve `FILE` normalizado se for cortável na Step; senão, UsageError."""
    if not raw_file or not raw_file.strip():
        raise UsageError(f"FILE ausente. Exemplo: {USAGE['cut']}")
    path = normalize_item_path(raw_file)
    items = step_items(manifest, step).cuttable_items
    if path not in items:
        listed = ", ".join(items) if items else "nenhum"
        raise UsageError(
            f"'{path}' não é cortável na Step {step}. Cortáveis: {listed}. "
            f"Veja: make cuttables N={step}"
        )
    return path


def step_items(manifest: Manifest, step: int) -> StepItems:
    try:
        return manifest.steps[step]
    except KeyError:
        raise ManifestError(f"A Step {step} não existe no Manifest.") from None


def current_tags(points_at_head: Iterable[str], tags: Sequence[str]) -> list[str]:
    """Tags do Manifest em que o HEAD está, na ordem do Manifest."""
    at_head = set(points_at_head)
    return [tag for tag in tags if tag in at_head]


def neighbor_tag(
    tags: Sequence[str],
    commits: Mapping[str, str],
    current: Sequence[str],
    direction: Direction,
) -> str | None:
    """Próxima ou anterior tag que aponta para um commit diferente do atual.

    `current` são as tags do HEAD (uma ou duas). `next` parte da última e
    `prev` da primeira, para pular a outra tag do mesmo commit.
    """
    head_commit = commits[current[0]]
    if direction == "next":
        candidates: Iterable[str] = tags[tags.index(current[-1]) + 1 :]
    else:
        candidates = reversed(tags[: tags.index(current[0])])
    for tag in candidates:
        if tag in commits and commits[tag] != head_commit:
            return tag
    return None


def would_overwrite(existing: bytes | None, incoming: bytes | None) -> bool:
    """Há um arquivo local com conteúdo diferente do que viria da tag?"""
    return existing is not None and incoming is not None and existing != incoming


def _string_tuple(value: object, where: str) -> tuple[str, ...]:
    if value is None:
        return ()
    if not isinstance(value, list) or not all(isinstance(i, str) for i in value):
        raise ManifestError(f"{where} deve ser uma lista de textos.")
    return tuple(value)


def _parse_step(number: int, entry: object) -> StepItems:
    if not isinstance(entry, dict):
        raise ManifestError(f"A Step {number} deve ser um objeto.")
    where = f"Step {number}"
    return StepItems(
        number=number,
        essential_items=_string_tuple(entry.get("essential_items"), where),
        cuttable_items=_string_tuple(entry.get("cuttable_items"), where),
        modified_items=_string_tuple(entry.get("modified_items"), where),
    )


def parse_manifest(data: object) -> Manifest:
    """Converte o JSON do Manifest, validando só o que este script usa."""
    if not isinstance(data, dict):
        raise ManifestError("O Manifest deve ser um objeto JSON.")
    tags = _string_tuple(data.get("tags"), "'tags'")
    if not tags:
        raise ManifestError("O Manifest não lista nenhuma tag em 'tags'.")
    raw_steps = data.get("steps")
    steps: dict[int, StepItems] = {}
    if isinstance(raw_steps, list):
        for entry in raw_steps:
            number = entry.get("step") if isinstance(entry, dict) else None
            if not isinstance(number, int):
                raise ManifestError("Cada Step de 'steps' precisa de 'step' inteiro.")
            steps[number] = _parse_step(number, entry)
    elif isinstance(raw_steps, dict):
        for key, entry in raw_steps.items():
            if not key.isdigit():
                raise ManifestError(f"Chave de Step inválida: '{key}'.")
            steps[int(key)] = _parse_step(int(key), entry)
    else:
        raise ManifestError("'steps' deve ser uma lista ou um objeto.")
    return Manifest(tags=tags, steps=steps)


def load_manifest(path: Path) -> Manifest:
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError:
        raise ManifestError(f"Manifest não encontrado: {path.as_posix()}") from None
    try:
        return parse_manifest(json.loads(raw))
    except json.JSONDecodeError as exc:
        raise ManifestError(f"Manifest com JSON inválido: {exc}") from exc


# --- Camada fina de Git -----------------------------------------------------


def run_git(repo: Path, *args: str) -> GitResult:
    """Único ponto que chama o Git: lista de argumentos, sem shell."""
    try:
        done = subprocess.run(
            ["git", "-C", str(repo), *args],
            capture_output=True,
            check=False,
        )
    except FileNotFoundError:
        raise StepNavError(
            "Git não encontrado. Instale o Git e tente de novo."
        ) from None
    return GitResult(done.returncode, done.stdout, done.stderr)


def git_has_commits(repo: Path) -> bool:
    """O HEAD aponta para um commit? Falso em um repositório recém-criado."""
    return run_git(repo, "rev-parse", "--verify", "--quiet", "HEAD").returncode == 0


def git_tags_at_head(repo: Path) -> list[str]:
    if not git_has_commits(repo):
        return []
    result = run_git(repo, "tag", "--points-at", "HEAD")
    if result.returncode != 0:
        raise StepNavError(result.err or "Não foi possível ler as tags do HEAD.")
    return result.out.split()


def git_tag_commits(repo: Path, tags: Sequence[str]) -> dict[str, str]:
    """Commit de cada tag que existe no repositório."""
    commits: dict[str, str] = {}
    for tag in tags:
        result = run_git(repo, "rev-parse", "--verify", "--quiet", f"{tag}^{{commit}}")
        if result.returncode == 0:
            commits[tag] = result.out
    return commits


def git_head_label(repo: Path) -> str:
    if not git_has_commits(repo):
        return "sem commits"
    branch = run_git(repo, "symbolic-ref", "--short", "--quiet", "HEAD")
    if branch.returncode == 0 and branch.out:
        return f"branch {branch.out}"
    commit = run_git(repo, "rev-parse", "--short", "HEAD")
    return f"commit {commit.out}"


def git_has_tracked_changes(repo: Path) -> bool:
    """Há alterações em arquivos rastreados (`git diff-index --quiet HEAD --`)?"""
    if not git_has_commits(repo):
        return False
    run_git(repo, "update-index", "-q", "--refresh")
    result = run_git(repo, "diff-index", "--quiet", "HEAD", "--")
    if result.returncode not in (0, 1):
        raise StepNavError(result.err or "Não foi possível verificar o repositório.")
    return result.returncode == 1


def git_checkout_tag(repo: Path, tag: str) -> GitResult:
    return run_git(repo, "checkout", "--quiet", tag)


def git_checkout_paths(repo: Path, tag: str, paths: Sequence[str]) -> GitResult:
    return run_git(repo, "checkout", tag, "--", *paths)


def git_file_at_tag(repo: Path, tag: str, path: str) -> bytes | None:
    result = run_git(repo, "show", f"{tag}:{path}")
    return result.stdout if result.returncode == 0 else None


# --- Comandos ---------------------------------------------------------------


def _fail(message: str) -> int:
    print(message, file=sys.stderr)
    return EXIT_FAILURE


def _report_position(repo: Path, manifest: Manifest, target: str) -> None:
    head_tags = current_tags(git_tags_at_head(repo), manifest.tags)
    commit = run_git(repo, "rev-parse", "--short", "HEAD").out
    message = f"Agora em {target} ({commit})."
    others = [tag for tag in head_tags if tag != target]
    if others:
        message += f" Mesmo commit de: {', '.join(others)}."
    print(message)


def _missing_tags(repo: Path, tags: Sequence[str]) -> list[str]:
    present = git_tag_commits(repo, tags)
    return [tag for tag in tags if tag not in present]


def _switch_to(repo: Path, manifest: Manifest, tag: str) -> int:
    """Troca para a tag, recusando se houver alterações rastreadas."""
    if tag not in git_tag_commits(repo, [tag]):
        return _fail(MISSING_TAG_MESSAGE.format(tags=tag))
    if git_has_tracked_changes(repo):
        return _fail(
            "Há alterações locais em arquivos rastreados. Troca cancelada, "
            "nada foi descartado.\n"
            f"Guarde as alterações antes: {STASH_HINT}"
        )
    result = git_checkout_tag(repo, tag)
    if result.returncode != 0:
        return _fail(
            f"O Git recusou a troca para {tag}:\n{result.err}\n"
            "Nada foi descartado. Guarde ou mova os arquivos citados "
            f"(ex.: {STASH_HINT}) e tente de novo."
        )
    _report_position(repo, manifest, tag)
    return EXIT_OK


def cmd_steps(repo: Path, manifest: Manifest) -> int:
    head_tags = current_tags(git_tags_at_head(repo), manifest.tags)
    commits = git_tag_commits(repo, manifest.tags)
    for tag in manifest.tags:
        mark = "->" if tag in head_tags else "  "
        commit = commits[tag][:SHORT_HASH_LENGTH] if tag in commits else "(ausente)"
        print(f"{mark} {tag}  {commit}")
    if not commits:
        print(
            "Nenhuma tag das Steps existe neste repositório ainda "
            f"({git_head_label(repo)}). Elas vêm do repositório do workshop."
        )
    elif not head_tags:
        print(
            f"O HEAD está fora das tags ({git_head_label(repo)}). "
            "Vá para uma delas: make start N=1"
        )
    return EXIT_OK


def cmd_neighbor(repo: Path, manifest: Manifest, direction: Direction) -> int:
    head_tags = current_tags(git_tags_at_head(repo), manifest.tags)
    if not head_tags:
        return _fail(
            "O HEAD não está em nenhuma tag das Steps. "
            "Vá para uma delas: make start N=1"
        )
    commits = git_tag_commits(repo, manifest.tags)
    target = neighbor_tag(manifest.tags, commits, head_tags, direction)
    if target is None:
        if direction == "next":
            print(f"Não há tag depois de {head_tags[-1]}. Nada foi alterado.")
        else:
            print(f"Não há tag antes de {head_tags[0]}. Nada foi alterado.")
        return EXIT_OK
    return _switch_to(repo, manifest, target)


def cmd_diff(repo: Path, step: int) -> int:
    start, done = start_tag(step), done_tag(step)
    missing = _missing_tags(repo, [start, done])
    if missing:
        return _fail(MISSING_TAG_MESSAGE.format(tags=", ".join(missing)))
    for extra in (["--stat"], []):
        result = run_git(repo, "--no-pager", "diff", *extra, start, done)
        if result.returncode != 0:
            return _fail(f"Não foi possível comparar {start} e {done}:\n{result.err}")
        if result.out:
            print(result.out)
    return EXIT_OK


def cmd_cuttables(manifest: Manifest, step: int) -> int:
    items = step_items(manifest, step).cuttable_items
    if not items:
        print(f"A Step {step} não tem arquivos cortáveis.")
        return EXIT_OK
    print(f"Cortáveis da Step {step} (de {done_tag(step)}):")
    for item in items:
        print(f"  {item}")
    return EXIT_OK


def _bring_files(repo: Path, step: int, paths: Sequence[str]) -> int:
    """Traz os arquivos de `step-N-done`, um a um e na ordem recebida."""
    tag = done_tag(step)
    if _missing_tags(repo, [tag]):
        return _fail(MISSING_TAG_MESSAGE.format(tags=tag))
    # Confere tudo antes de tocar em qualquer arquivo, para não perder edições.
    for path in paths:
        local = repo / path
        existing = local.read_bytes() if local.is_file() else None
        if would_overwrite(existing, git_file_at_tag(repo, tag, path)):
            return _fail(
                f"'{path}' já existe aqui com conteúdo diferente de {tag}. "
                "Nada foi alterado. Guarde ou mova o arquivo e tente de novo."
            )
    for path in paths:
        result = git_checkout_paths(repo, tag, [path])
        if result.returncode != 0:
            return _fail(f"Não foi possível trazer '{path}' de {tag}:\n{result.err}")
        print(f"Trouxe {path} de {tag}.")
    return EXIT_OK


def cmd_cut(repo: Path, manifest: Manifest, step: int, raw_file: str | None) -> int:
    path = resolve_cuttable(manifest, step, raw_file)
    return _bring_files(repo, step, [path])


def cmd_cutall(repo: Path, manifest: Manifest, step: int) -> int:
    items = step_items(manifest, step).cuttable_items
    if not items:
        print(f"A Step {step} não tem arquivos cortáveis.")
        return EXIT_OK
    return _bring_files(repo, step, items)


def _dispatch(command: str, args: Sequence[str], repo: Path) -> int:
    step = 0
    if command in COMMANDS_WITH_STEP:
        step = parse_step_number(args[0] if args else None, command)
    manifest = load_manifest(repo / MANIFEST_RELATIVE)
    if command == "steps":
        return cmd_steps(repo, manifest)
    if command in ("next", "prev"):
        return cmd_neighbor(repo, manifest, "next" if command == "next" else "prev")
    if command == "start":
        return _switch_to(repo, manifest, start_tag(step))
    if command == "done":
        return _switch_to(repo, manifest, done_tag(step))
    if command == "diff":
        return cmd_diff(repo, step)
    if command == "cuttables":
        return cmd_cuttables(manifest, step)
    if command == "cut":
        return cmd_cut(repo, manifest, step, args[1] if len(args) > 1 else None)
    return cmd_cutall(repo, manifest, step)


def main(argv: Sequence[str] | None = None, repo: Path | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    root = ROOT if repo is None else repo
    if not args or args[0] not in USAGE:
        print("Comandos: " + ", ".join(USAGE), file=sys.stderr)
        print("Exemplo: make steps", file=sys.stderr)
        return EXIT_USAGE
    try:
        return _dispatch(args[0], args[1:], root)
    except UsageError as exc:
        print(exc, file=sys.stderr)
        return EXIT_USAGE
    except (ManifestError, StepNavError) as exc:
        return _fail(str(exc))


if __name__ == "__main__":
    sys.exit(main())
