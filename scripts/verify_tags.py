"""Verificação das seis tags do repositório do workshop.

Executado pela pessoa palestrante antes de publicar qualquer tag. O script lê
`scripts/tags_manifest.json` e confirma, nesta ordem:
  1. Critérios do repositório (sem executar código do projeto):
     - existem exatamente as seis tags do manifesto, em ordem linear de
       ancestralidade e sem merges (duas tags podem apontar para o mesmo commit);
     - a tag inicial da Step N aponta para o mesmo commit da tag final da Step
       N-1 e é diferente da tag final da própria Step;
     - cada arquivo essencial e cada arquivo cortável está ausente na tag
       inicial e presente na tag final da sua Step;
     - cada arquivo modificado existe nas duas tags, com conteúdo diferente.
  2. Critérios por commit, em um `git worktree` temporário e isolado:
     `make install`, `make check`, `make lint`, `make typecheck` e `make test` e,
     nos commits aplicáveis, `make run` (`uvicorn app.main:create_app --factory`)
     numa porta livre com `GET /health` respondendo 200. Um commit com duas tags
     é verificado uma única vez.

Para cada tag imprime `PASS` ou `FAIL` com a etapa que falhou, remove o
worktree e termina com status diferente de zero se qualquer critério falhar.
A lógica de comparação fica em funções puras, sem acesso ao Git nem ao disco,
para ser testada sem criar tags no repositório.

Uso:
    python scripts/verify_tags.py                    # tudo
    python scripts/verify_tags.py --structure-only   # só os critérios do repositório
    python scripts/verify_tags.py --tags step-1-done # só algumas tags
"""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any

# Caminhos padrão, relativos a este arquivo (scripts/ -> raiz do repositório).
SCRIPTS_DIR = Path(__file__).resolve().parent
DEFAULT_REPO = SCRIPTS_DIR.parent
DEFAULT_MANIFEST = SCRIPTS_DIR / "tags_manifest.json"

# Alvos do Make executados, em ordem, em cada commit, com o tempo máximo de
# cada um em segundos.
MAKE_TARGETS: tuple[tuple[str, int], ...] = (
    ("install", 900),
    ("check", 120),
    ("lint", 120),
    ("typecheck", 300),
    ("test", 300),
)
# Etapa extra, executada só nos commits aplicáveis.
RUN_STEP = "run"

# Tempo máximo para o servidor responder a `GET /health` depois do `make run`.
HEALTH_TIMEOUT = 40.0
HEALTH_INTERVAL = 0.3
HEALTH_HOST = "127.0.0.1"

# Quantidade de linhas finais da saída exibidas quando uma etapa falha.
TAIL_LINES = 15


class ManifestError(ValueError):
    """O manifesto está malformado ou é inconsistente."""


class GitError(RuntimeError):
    """Um comando do Git falhou."""


# --------------------------------------------------------------------------
# Modelo do manifesto
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class StepSpec:
    """Uma Step: suas tags e os arquivos que o verificador acompanha."""

    number: int
    live: str
    start_tag: str
    done_tag: str
    essential_items: tuple[str, ...]
    cuttable_items: tuple[str, ...]
    modified_items: tuple[str, ...]


@dataclass(frozen=True)
class Manifest:
    """Manifesto completo: tags na ordem esperada, tags com `make run` e Steps."""

    tags: tuple[str, ...]
    run_tags: tuple[str, ...]
    steps: tuple[StepSpec, ...]


@dataclass(frozen=True)
class Finding:
    """Uma falha de critério do repositório."""

    criterion: str
    message: str


@dataclass(frozen=True)
class CommitPlan:
    """Um commit a verificar, as tags que apontam para ele e se roda `make run`."""

    commit: str
    tags: tuple[str, ...]
    run_health: bool


@dataclass(frozen=True)
class CommitResult:
    """Resultado da verificação de um commit: etapa que falhou e detalhes."""

    tags: tuple[str, ...]
    failed_step: str | None = None
    detail: str = ""

    @property
    def passed(self) -> bool:
        return self.failed_step is None


def _require_str_list(data: Mapping[str, Any], key: str, where: str) -> tuple[str, ...]:
    """Lê `data[key]` como lista de textos; levanta ManifestError se inválida."""
    value = data.get(key)
    if not isinstance(value, list) or not all(isinstance(i, str) for i in value):
        raise ManifestError(f"{where}: '{key}' deve ser uma lista de textos.")
    return tuple(value)


def _check_relative_paths(paths: Sequence[str], where: str) -> None:
    """Garante que cada caminho é relativo, em formato POSIX e sem `..`."""
    for path in paths:
        parsed = PurePosixPath(path)
        if parsed.is_absolute() or ".." in parsed.parts or "\\" in path or not path:
            raise ManifestError(f"{where}: caminho inválido {path!r}.")


def _check_no_duplicates(paths: Sequence[str], where: str) -> None:
    """Um arquivo aparece uma única vez entre os itens de uma Step."""
    repeated = sorted({path for path in paths if paths.count(path) > 1})
    if repeated:
        raise ManifestError(f"{where}: arquivos repetidos nas listas: {repeated}.")


def _parse_step(raw: object) -> StepSpec:
    """Valida uma Step do manifesto."""
    if not isinstance(raw, dict):
        raise ManifestError("manifesto: cada item de 'steps' deve ser um objeto.")
    number = raw.get("step")
    if not isinstance(number, int) or isinstance(number, bool):
        raise ManifestError("manifesto: 'step' deve ser um número inteiro.")
    where = f"step {number}"
    start_tag, done_tag = raw.get("start_tag"), raw.get("done_tag")
    if not isinstance(start_tag, str) or not isinstance(done_tag, str):
        raise ManifestError(f"{where}: 'start_tag' e 'done_tag' são obrigatórias.")
    essential = _require_str_list(raw, "essential_items", where)
    cuttable = _require_str_list(raw, "cuttable_items", where)
    modified = _require_str_list(raw, "modified_items", where)
    every_item = essential + cuttable + modified
    _check_relative_paths(every_item, where)
    _check_no_duplicates(every_item, where)
    return StepSpec(
        number=number,
        live=str(raw.get("live", "")),
        start_tag=start_tag,
        done_tag=done_tag,
        essential_items=essential,
        cuttable_items=cuttable,
        modified_items=modified,
    )


def parse_manifest(data: Any) -> Manifest:
    """Valida o JSON do manifesto e devolve um `Manifest`.

    Confere que as tags são únicas, que cada Step usa duas tags do manifesto e
    que a ordem das tags é inicial e final de cada Step em sequência.
    """
    if not isinstance(data, dict):
        raise ManifestError("O manifesto deve ser um objeto JSON.")
    tags = _require_str_list(data, "tags", "manifesto")
    run_tags = _require_str_list(data, "run_tags", "manifesto")
    if len(set(tags)) != len(tags):
        raise ManifestError("manifesto: 'tags' contém valores repetidos.")
    unknown_run = [tag for tag in run_tags if tag not in tags]
    if unknown_run:
        raise ManifestError(f"manifesto: 'run_tags' fora de 'tags': {unknown_run}.")
    raw_steps = data.get("steps")
    if not isinstance(raw_steps, list) or not raw_steps:
        raise ManifestError("manifesto: 'steps' deve ser uma lista não vazia.")
    steps = [_parse_step(raw) for raw in raw_steps]
    expected_order = tuple(
        tag for step in steps for tag in (step.start_tag, step.done_tag)
    )
    if expected_order != tags:
        raise ManifestError(
            "manifesto: 'tags' deve listar, em ordem, a tag inicial e a final de "
            f"cada Step. Esperado {list(expected_order)}, encontrado {list(tags)}."
        )
    return Manifest(tags=tags, run_tags=run_tags, steps=tuple(steps))


def load_manifest(path: Path = DEFAULT_MANIFEST) -> Manifest:
    """Lê e valida o manifesto em disco."""
    try:
        with open(path, encoding="utf-8") as file:
            data = json.load(file)
    except FileNotFoundError as error:
        raise ManifestError(f"Manifesto não encontrado: {path}.") from error
    except json.JSONDecodeError as error:
        raise ManifestError(f"Manifesto com JSON inválido ({error}).") from error
    return parse_manifest(data)


# --------------------------------------------------------------------------
# Funções puras de comparação (critérios do repositório)
# --------------------------------------------------------------------------


def check_tag_set(existing: Sequence[str], expected: Sequence[str]) -> list[str]:
    """Confirma que existem exatamente as tags esperadas.

    Devolve uma mensagem por tag ausente e por tag inesperada.
    """
    existing_set, expected_set = set(existing), set(expected)
    errors = [f"tag ausente: {tag}" for tag in expected if tag not in existing_set]
    errors += [f"tag inesperada: {tag}" for tag in sorted(existing_set - expected_set)]
    return errors


def check_tag_order(
    tag_commits: Mapping[str, str],
    expected_order: Sequence[str],
    history: Sequence[str],
) -> list[str]:
    """Confirma que as tags estão em ordem linear de ancestralidade.

    `history` são os commits ancestrais da última tag, do mais antigo ao mais
    novo (`git rev-list --reverse`). O commit de cada tag deve estar nesse
    histórico e, de uma tag para a seguinte, a posição não pode diminuir. Duas
    tags seguidas podem apontar para o mesmo commit.
    """
    position = {commit: index for index, commit in enumerate(history)}
    errors: list[str] = []
    previous_tag: str | None = None
    previous_pos = -1
    for tag in expected_order:
        commit = tag_commits.get(tag)
        if commit is None:
            errors.append(f"{tag}: commit não encontrado")
            continue
        pos = position.get(commit)
        if pos is None:
            errors.append(f"{tag}: não é ancestral da última tag")
            continue
        if previous_tag is not None and pos < previous_pos:
            errors.append(f"{tag} é anterior a {previous_tag}")
            continue
        previous_tag, previous_pos = tag, pos
    return errors


def check_no_merges(merge_commits: Sequence[str]) -> list[str]:
    """Confirma que o histórico até a última tag não tem commits de merge."""
    return [f"commit de merge no histórico: {commit[:10]}" for commit in merge_commits]


def check_step_commits(
    step_tags: Sequence[tuple[str, str]],
    tag_commits: Mapping[str, str],
) -> list[str]:
    """Confere os commits das tags de cada Step, comparando os hashes.

    `step_tags` traz o par (tag inicial, tag final) de cada Step, em ordem. A
    tag inicial da Step N deve apontar para o mesmo commit da tag final da Step
    N-1, e as duas tags da mesma Step devem apontar para commits diferentes.
    Tags sem commit conhecido são ignoradas (a ausência é reportada à parte).
    """
    errors: list[str] = []
    previous_done: str | None = None
    for start, done in step_tags:
        start_commit, done_commit = tag_commits.get(start), tag_commits.get(done)
        if start_commit is not None and start_commit == done_commit:
            errors.append(f"{start} e {done} apontam para o mesmo commit")
        if previous_done is not None:
            previous_commit = tag_commits.get(previous_done)
            if (
                start_commit is not None
                and previous_commit is not None
                and start_commit != previous_commit
            ):
                errors.append(
                    f"{start} deveria apontar para o mesmo commit de {previous_done}"
                )
        previous_done = done
    return errors


def check_added_items(
    items: Sequence[str],
    start_blobs: Mapping[str, str | None],
    done_blobs: Mapping[str, str | None],
) -> list[str]:
    """Cada arquivo deve faltar na tag inicial e existir na tag final.

    Vale para os arquivos essenciais e para os cortáveis. Os mapas ligam o
    caminho ao identificador do conteúdo (`None` = ausente).
    """
    errors: list[str] = []
    for path in items:
        if start_blobs.get(path) is not None:
            errors.append(f"{path}: presente na tag inicial, deveria estar ausente")
        if done_blobs.get(path) is None:
            errors.append(f"{path}: ausente na tag final, deveria estar presente")
    return errors


def check_modified_items(
    items: Sequence[str],
    start_blobs: Mapping[str, str | None],
    done_blobs: Mapping[str, str | None],
) -> list[str]:
    """Cada arquivo modificado deve existir nas duas tags com conteúdo diferente.

    Compara o identificador do conteúdo (hash do blob do Git).
    """
    errors: list[str] = []
    for path in items:
        start, done = start_blobs.get(path), done_blobs.get(path)
        if start is None:
            errors.append(f"{path}: ausente na tag inicial")
        elif done is None:
            errors.append(f"{path}: ausente na tag final")
        elif start == done:
            errors.append(f"{path}: conteúdo igual nas duas tags, deveria mudar")
    return errors


def plan_commits(
    tags: Sequence[str],
    tag_commits: Mapping[str, str],
    run_tags: Sequence[str],
) -> list[CommitPlan]:
    """Agrupa as tags por commit, para rodar o `make` uma vez por commit.

    A ordem segue a primeira tag de cada commit. O `make run` entra no plano se
    qualquer tag do commit estiver em `run_tags`.
    """
    grouped: dict[str, list[str]] = {}
    for tag in tags:
        grouped.setdefault(tag_commits[tag], []).append(tag)
    return [
        CommitPlan(commit, tuple(group), any(tag in run_tags for tag in group))
        for commit, group in grouped.items()
    ]


def plan_make_steps(run_health: bool) -> list[str]:
    """Etapas executadas em um commit: os alvos do Make e, se aplicável, `run`."""
    steps = [name for name, _ in MAKE_TARGETS]
    if run_health:
        steps.append(RUN_STEP)
    return steps


def format_result_lines(result: CommitResult) -> list[str]:
    """Uma linha por tag: `PASS` ou `FAIL` com a etapa que falhou."""
    lines: list[str] = []
    for tag in result.tags:
        others = [other for other in result.tags if other != tag]
        shared = f" (mesmo commit de {', '.join(others)})" if others else ""
        if result.passed:
            lines.append(f"PASS {tag}{shared}")
        else:
            lines.append(f"FAIL {tag}: etapa '{result.failed_step}'{shared}")
    return lines


def tail(text: str, lines: int = TAIL_LINES) -> str:
    """Devolve as últimas `lines` linhas de um texto."""
    return "\n".join(text.strip().splitlines()[-lines:])


# --------------------------------------------------------------------------
# Git
# --------------------------------------------------------------------------


def git(repo: Path, *args: str) -> str:
    """Executa `git` em `repo` e devolve a saída; levanta GitError se falhar."""
    completed = subprocess.run(
        ["git", *args],
        cwd=repo,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if completed.returncode != 0:
        raise GitError(f"git {' '.join(args)}: {completed.stderr.strip()}")
    return completed.stdout


def list_tags(repo: Path) -> list[str]:
    """Todas as tags do repositório."""
    return git(repo, "tag", "--list").split()


def tag_commit(repo: Path, tag: str) -> str:
    """Commit apontado por uma tag (resolve tags anotadas)."""
    return git(repo, "rev-parse", "--verify", f"{tag}^{{commit}}").strip()


def blob_id(repo: Path, tag: str, path: str) -> str | None:
    """Identificador do conteúdo de `path` na tag, ou `None` se não existir."""
    completed = subprocess.run(
        ["git", "rev-parse", "--verify", "--quiet", f"{tag}:{path}"],
        cwd=repo,
        capture_output=True,
        text=True,
    )
    if completed.returncode != 0:
        return None
    return completed.stdout.strip() or None


def collect_blobs(repo: Path, tag: str, paths: Sequence[str]) -> dict[str, str | None]:
    """Mapa caminho -> identificador do conteúdo para uma tag."""
    return {path: blob_id(repo, tag, path) for path in paths}


# --------------------------------------------------------------------------
# Critérios do repositório
# --------------------------------------------------------------------------


def verify_repository(repo: Path, manifest: Manifest) -> list[Finding]:
    """Executa os critérios do repositório e devolve as falhas encontradas."""
    findings: list[Finding] = []

    # Exatamente as seis tags.
    present = set(list_tags(repo))
    errors = check_tag_set(sorted(present), manifest.tags)
    findings += [Finding("tags", message) for message in errors]

    # Ordem linear e commits compartilhados. Só dá para checar com todas as tags.
    if all(tag in present for tag in manifest.tags):
        commits = {tag: tag_commit(repo, tag) for tag in manifest.tags}
        last = manifest.tags[-1]
        history = git(repo, "rev-list", "--reverse", last).split()
        merges = git(repo, "rev-list", "--merges", last).split()
        for message in check_tag_order(commits, manifest.tags, history):
            findings.append(Finding("ordem das tags", message))
        for message in check_no_merges(merges):
            findings.append(Finding("histórico linear", message))
        step_tags = [(step.start_tag, step.done_tag) for step in manifest.steps]
        for message in check_step_commits(step_tags, commits):
            findings.append(Finding("commits das Steps", message))

    # Arquivos essenciais, cortáveis e modificados de cada Step.
    for step in manifest.steps:
        if step.start_tag not in present or step.done_tag not in present:
            continue  # a ausência da tag já foi reportada acima
        paths = step.essential_items + step.cuttable_items + step.modified_items
        start_blobs = collect_blobs(repo, step.start_tag, paths)
        done_blobs = collect_blobs(repo, step.done_tag, paths)
        label = f"Step {step.number}"
        checks = (
            ("essenciais", check_added_items, step.essential_items),
            ("cortáveis", check_added_items, step.cuttable_items),
            ("modificados", check_modified_items, step.modified_items),
        )
        for name, check, items in checks:
            for message in check(items, start_blobs, done_blobs):
                findings.append(Finding(f"{label}: arquivos {name}", message))
    return findings


# --------------------------------------------------------------------------
# Execução de comandos e do servidor
# --------------------------------------------------------------------------


@dataclass
class CommandResult:
    """Resultado de um comando: código de saída, saída combinada e timeout."""

    returncode: int
    output: str = ""
    timed_out: bool = False

    @property
    def ok(self) -> bool:
        return self.returncode == 0 and not self.timed_out


def clean_env() -> dict[str, str]:
    """Ambiente dos comandos filhos, sem o venv ativo do script chamador.

    O Makefile usa o `.venv` do worktree; um `VIRTUAL_ENV` herdado só causaria
    avisos do uv e confusão.
    """
    env = dict(os.environ)
    env.pop("VIRTUAL_ENV", None)
    return env


def run_make(target: str, cwd: Path, timeout: float, *extra: str) -> CommandResult:
    """Executa `make <target>` em `cwd` e captura a saída."""
    try:
        completed = subprocess.run(
            ["make", target, *extra],
            cwd=cwd,
            env=clean_env(),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
    except subprocess.TimeoutExpired as error:
        partial = error.stdout or b""
        text = (
            partial.decode("utf-8", "replace")
            if isinstance(partial, bytes)
            else partial
        )
        return CommandResult(-1, text, timed_out=True)
    return CommandResult(completed.returncode, completed.stdout + completed.stderr)


def find_free_port(host: str = HEALTH_HOST) -> int:
    """Pede ao sistema uma porta livre em `host` e a devolve."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind((host, 0))
        return sock.getsockname()[1]


def fetch_status(url: str, timeout: float = 2.0) -> int | None:
    """GET em `url` e devolve o status HTTP, ou `None` se não conectou."""
    # Ignora proxies do ambiente: a requisição é sempre para localhost.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(url, timeout=timeout) as response:
            return response.status
    except urllib.error.HTTPError as error:
        return error.code
    except (urllib.error.URLError, OSError):
        return None


def wait_for_health(
    port: int,
    is_alive: Callable[[], bool],
    timeout: float = HEALTH_TIMEOUT,
    fetch: Callable[[str], int | None] = fetch_status,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
) -> tuple[bool, str]:
    """Espera `GET /health` responder 200.

    Devolve `(True, "")` em caso de sucesso, ou `(False, motivo)`. Falha na hora
    se o servidor responder com status diferente de 200 ou se o processo
    encerrar antes de responder. As dependências (HTTP, relógio) são
    parâmetros para a função poder ser testada sem rede.
    """
    url = f"http://{HEALTH_HOST}:{port}/health"
    deadline = clock() + timeout
    while True:
        status = fetch(url)
        if status == 200:
            return True, ""
        if status is not None:
            return False, f"GET /health respondeu {status} (esperado 200)"
        if not is_alive():
            return False, "o processo de `make run` encerrou antes de responder"
        if clock() >= deadline:
            return False, f"GET /health sem resposta em {timeout:.0f}s"
        sleep(HEALTH_INTERVAL)


def stop_process_tree(process: subprocess.Popen[Any]) -> None:
    """Encerra o `make run` e todos os seus filhos (shell, uvicorn e reload)."""
    if process.poll() is not None:
        return
    if os.name == "nt":
        subprocess.run(
            ["taskkill", "/F", "/T", "/PID", str(process.pid)],
            capture_output=True,
        )
    else:
        # O processo foi iniciado em um grupo próprio (start_new_session).
        try:
            os.killpg(os.getpgid(process.pid), signal.SIGTERM)
        except ProcessLookupError:
            return
    try:
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        if os.name != "nt":
            with contextlib.suppress(ProcessLookupError):
                os.killpg(os.getpgid(process.pid), signal.SIGKILL)
        else:
            process.kill()
        process.wait(timeout=10)


def run_and_check_health(cwd: Path) -> CommandResult:
    """Executa `make run` em segundo plano numa porta livre e checa `/health`.

    O processo é sempre encerrado ao final, inclusive em caso de erro.
    """
    port = find_free_port()
    with tempfile.TemporaryFile(mode="w+", encoding="utf-8", errors="replace") as log:
        process = subprocess.Popen(
            ["make", RUN_STEP, f"PORT={port}"],
            cwd=cwd,
            env=clean_env(),
            stdout=log,
            stderr=subprocess.STDOUT,
            start_new_session=(os.name != "nt"),
        )
        try:
            ok, reason = wait_for_health(port, lambda: process.poll() is None)
            if ok:
                return CommandResult(0, f"GET /health respondeu 200 na porta {port}")
            stop_process_tree(process)
            log.seek(0)
            return CommandResult(1, f"{reason}\n{log.read()}")
        finally:
            stop_process_tree(process)


# --------------------------------------------------------------------------
# Verificação por commit
# --------------------------------------------------------------------------


@dataclass
class Worktree:
    """Worktree temporário de um commit; remove tudo ao sair do bloco `with`."""

    repo: Path
    name: str
    commit: str
    root: Path = field(
        default_factory=lambda: Path(tempfile.mkdtemp(prefix="verify-tags-"))
    )

    @property
    def path(self) -> Path:
        return self.root / self.name

    def __enter__(self) -> Worktree:
        try:
            git(self.repo, "worktree", "add", "--detach", str(self.path), self.commit)
        except GitError:
            shutil.rmtree(self.root, ignore_errors=True)
            raise
        return self

    def __exit__(self, *exc_info: object) -> None:
        with contextlib.suppress(GitError):
            git(self.repo, "worktree", "remove", "--force", str(self.path))
        shutil.rmtree(self.root, ignore_errors=True)
        with contextlib.suppress(GitError):
            git(self.repo, "worktree", "prune")


def verify_commit(repo: Path, plan: CommitPlan) -> CommitResult:
    """Cria o worktree do commit, executa as etapas e remove o worktree."""
    label = "/".join(plan.tags)
    try:
        worktree = Worktree(repo, plan.tags[0], plan.commit)
        with worktree:
            for step in plan_make_steps(plan.run_health):
                print(f"  [{label}] make {step}...", flush=True)
                if step == RUN_STEP:
                    result = run_and_check_health(worktree.path)
                else:
                    timeout = dict(MAKE_TARGETS)[step]
                    result = run_make(step, worktree.path, timeout)
                if not result.ok:
                    reason = "tempo esgotado\n" if result.timed_out else ""
                    return CommitResult(
                        plan.tags, f"make {step}", reason + tail(result.output)
                    )
    except GitError as error:
        return CommitResult(plan.tags, "worktree", str(error))
    return CommitResult(plan.tags)


# --------------------------------------------------------------------------
# Execução
# --------------------------------------------------------------------------


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Verifica as tags do workshop.")
    parser.add_argument(
        "--repo", type=Path, default=DEFAULT_REPO, help="raiz do repositório"
    )
    parser.add_argument(
        "--manifest", type=Path, default=DEFAULT_MANIFEST, help="manifesto das tags"
    )
    parser.add_argument(
        "--structure-only",
        action="store_true",
        help="só os critérios do repositório (sem make install/run)",
    )
    parser.add_argument(
        "--tags",
        nargs="+",
        metavar="TAG",
        help="executa os comandos do Make apenas nestas tags",
    )
    return parser.parse_args(argv)


def verify_selected_tags(
    repo: Path, manifest: Manifest, selected: Sequence[str]
) -> list[CommitResult]:
    """Roda as etapas do Make nas tags escolhidas, uma vez por commit."""
    present = set(list_tags(repo))
    results = [
        CommitResult((tag,), "tag inexistente")
        for tag in selected
        if tag not in present
    ]
    existing = [tag for tag in selected if tag in present]
    commits = {tag: tag_commit(repo, tag) for tag in existing}
    for plan in plan_commits(existing, commits, manifest.run_tags):
        results.append(verify_commit(repo, plan))
    return results


def main(argv: Sequence[str] | None = None) -> int:
    """Ponto de entrada: devolve 0 só se todos os critérios passarem."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    args = parse_args(argv)
    repo = args.repo.resolve()
    try:
        manifest = load_manifest(args.manifest)
    except ManifestError as error:
        print(f"ERRO: {error}", file=sys.stderr)
        return 2
    selected = list(args.tags) if args.tags else list(manifest.tags)
    unknown = [tag for tag in selected if tag not in manifest.tags]
    if unknown:
        print(f"ERRO: tags fora do manifesto: {unknown}", file=sys.stderr)
        return 2
    if not args.structure_only and shutil.which("make") is None:
        print("ERRO: o comando 'make' não foi encontrado.", file=sys.stderr)
        return 2

    failed: list[CommitResult] = []
    try:
        print("== Critérios do repositório ==")
        findings = verify_repository(repo, manifest)
        for finding in findings:
            print(f"FAIL {finding.criterion}: {finding.message}")
        if not findings:
            print("PASS seis tags, ordem linear e arquivos de cada Step")
        if not args.structure_only:
            print("== Critérios por commit ==")
            for result in verify_selected_tags(repo, manifest, selected):
                for line in format_result_lines(result):
                    print(line, flush=True)
                if not result.passed:
                    failed.append(result)
                    if result.detail:
                        indented = result.detail.replace("\n", "\n    ")
                        print(f"    {indented}")
    except GitError as error:
        print(f"ERRO: {error}", file=sys.stderr)
        return 2

    if findings or failed:
        print("\nRESULTADO: FAIL. Não publique as tags até corrigir as falhas acima.")
        return 1
    print("\nRESULTADO: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
