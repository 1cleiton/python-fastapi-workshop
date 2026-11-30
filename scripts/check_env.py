"""Verifica se o ambiente está pronto para o workshop.

Executado por `make check` com o Python de `.venv`. Usa apenas a biblioteca
padrão e as dependências do próprio projeto, e não importa `app/main.py`, então
funciona em qualquer uma das seis tags (inclusive na `step-1-start`).

Verificações, nesta ordem:
  1. Versão do Python (3.11 ou superior).
  2. Dependências de execução e de desenvolvimento (extra `dev`) do
     `pyproject.toml` importáveis no ambiente atual.
  3. uvicorn sobe uma aplicação ASGI mínima, própria deste script, em
     127.0.0.1 e responde a uma requisição HTTP.

Cada verificação bem-sucedida imprime `OK: <verificação>`. Na primeira falha,
imprime `FALHOU: <verificação>` com uma orientação de correção e encerra com
status diferente de zero.
"""

from __future__ import annotations

import importlib
import importlib.metadata
import re
import socket
import sys
import threading
import time
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

try:
    import tomllib
except ModuleNotFoundError:  # Python < 3.11: a verificação de versão falha antes
    tomllib = None

# Versão mínima do Python exigida pelo workshop.
MIN_PYTHON = (3, 11)

# Caminho do pyproject.toml, relativo a este arquivo (scripts/ -> raiz).
PYPROJECT_PATH = Path(__file__).resolve().parent.parent / "pyproject.toml"

# Tempo máximo, em segundos, para o servidor subir e para a requisição HTTP.
SERVER_START_TIMEOUT = 10.0
HTTP_TIMEOUT = 5.0

# Corpo devolvido pela aplicação ASGI mínima e esperado na resposta HTTP.
PING_BODY = b"ok"


@dataclass(frozen=True)
class CheckResult:
    """Resultado de uma verificação: nome, sucesso e orientação de correção."""

    name: str
    ok: bool
    hint: str = ""


# --------------------------------------------------------------------------
# Verificação 1: versão do Python
# --------------------------------------------------------------------------


def check_python_version(version_info: tuple = sys.version_info) -> CheckResult:
    """Confirma que a versão do Python é 3.11 ou superior.

    Recebe `version_info` como parâmetro para poder ser testada sem trocar o
    interpretador.
    """
    found = ".".join(str(part) for part in tuple(version_info)[:3])
    required = ".".join(str(part) for part in MIN_PYTHON)
    if tuple(version_info)[:2] >= MIN_PYTHON:
        return CheckResult(f"Python {found} (mínimo {required})", True)
    return CheckResult(
        f"Python {required} ou superior (encontrado {found})",
        False,
        f"Instale o Python {required}+ (por exemplo, `uv python install 3.12`) "
        "e execute `make install` novamente.",
    )


# --------------------------------------------------------------------------
# Verificação 2: dependências do pyproject.toml
# --------------------------------------------------------------------------


def parse_requirement_name(requirement: str) -> str:
    """Extrai o nome da distribuição de uma linha como `fastapi>=0.115,<1.0`.

    Ignora extras (`uvicorn[standard]`), limites de versão e marcadores de
    ambiente (`; python_version < "3.12"`).
    """
    match = re.match(r"\s*([A-Za-z0-9][A-Za-z0-9._-]*)", requirement)
    if match is None:
        raise ValueError(f"Dependência inválida no pyproject.toml: {requirement!r}")
    return match.group(1)


def load_dependencies(pyproject_path: Path = PYPROJECT_PATH) -> list[str]:
    """Lê os nomes de `[project].dependencies` e do extra `dev` do pyproject.toml."""
    with open(pyproject_path, "rb") as file:
        data = tomllib.load(file)
    project = data.get("project", {})
    requirements = [
        *project.get("dependencies", []),
        *project.get("optional-dependencies", {}).get("dev", []),
    ]
    return [parse_requirement_name(item) for item in requirements]


def _normalize(name: str) -> str:
    """Normaliza o nome de uma distribuição (PEP 503): minúsculas e `-`."""
    return re.sub(r"[-_.]+", "-", name).lower()


def import_names_for(distribution: str) -> list[str]:
    """Devolve os nomes de import possíveis de uma distribuição.

    O nome da distribuição nem sempre é o nome do módulo (`pydantic-settings`
    é importado como `pydantic_settings`, `pytest-asyncio` como
    `pytest_asyncio`). Primeiro consulta os metadados instalados; se não achar
    nada, usa o nome da distribuição trocando `-` por `_`.
    """
    wanted = _normalize(distribution)
    names: list[str] = []
    try:
        mapping = importlib.metadata.packages_distributions()
    except Exception:  # metadados corrompidos não devem derrubar o script
        mapping = {}
    for module, distributions in mapping.items():
        if wanted in {_normalize(item) for item in distributions}:
            names.append(module)
    fallback = re.sub(r"[-.]+", "_", distribution).lower()
    if fallback not in names:
        names.append(fallback)
    return names


def is_importable(
    distribution: str,
    importer: Callable[[str], object] = importlib.import_module,
) -> bool:
    """Informa se algum módulo da distribuição pode ser importado."""
    for module in import_names_for(distribution):
        try:
            importer(module)
        except Exception:
            continue
        return True
    return False


def find_missing_dependencies(
    distributions: list[str],
    importer: Callable[[str], object] = importlib.import_module,
) -> list[str]:
    """Devolve as distribuições que não puderam ser importadas."""
    return [item for item in distributions if not is_importable(item, importer)]


def check_dependencies(pyproject_path: Path = PYPROJECT_PATH) -> CheckResult:
    """Confirma que cada dependência (execução e `dev`) é importável."""
    name = "Dependências do pyproject.toml instaladas"
    try:
        distributions = load_dependencies(pyproject_path)
    except FileNotFoundError:
        return CheckResult(
            "Leitura do pyproject.toml",
            False,
            f"Arquivo não encontrado em {pyproject_path}. Execute o comando "
            "na raiz do repositório.",
        )
    except (tomllib.TOMLDecodeError, ValueError) as error:
        return CheckResult(
            "Leitura do pyproject.toml",
            False,
            f"O pyproject.toml está inválido ({error}). Restaure o arquivo "
            "com `git checkout -- pyproject.toml`.",
        )
    missing = find_missing_dependencies(distributions)
    if not missing:
        return CheckResult(f"{name} ({len(distributions)})", True)
    return CheckResult(
        f"{name} (faltando: {', '.join(missing)})",
        False,
        "Execute `make install` para instalar as dependências e, depois, "
        "`make check` novamente. Se já instalou, confirme que está usando o "
        "Python de `.venv`.",
    )


# --------------------------------------------------------------------------
# Verificação 3: uvicorn + aplicação ASGI mínima
# --------------------------------------------------------------------------


async def minimal_app(scope, receive, send):
    """Aplicação ASGI mínima, própria deste script (não é `app.main`)."""
    if scope["type"] != "http":
        return
    await send(
        {
            "type": "http.response.start",
            "status": 200,
            "headers": [(b"content-type", b"text/plain")],
        }
    )
    await send({"type": "http.response.body", "body": PING_BODY})


def bind_free_port(host: str = "127.0.0.1") -> socket.socket:
    """Reserva uma porta livre e devolve o socket já ligado.

    O mesmo socket é entregue ao uvicorn, o que evita a disputa entre achar a
    porta e o servidor ocupá-la.
    """
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        sock.bind((host, 0))
    except OSError:
        sock.close()
        raise
    return sock


def fetch(url: str, timeout: float = HTTP_TIMEOUT) -> tuple[int, bytes]:
    """Faz um GET e devolve (status, corpo), usando só a biblioteca padrão."""
    # Ignora proxies do ambiente: a requisição é sempre para 127.0.0.1.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(url, timeout=timeout) as response:
        return response.status, response.read()


def check_uvicorn_serves_http(host: str = "127.0.0.1") -> CheckResult:
    """Sobe a aplicação mínima com uvicorn, faz uma requisição e encerra."""
    name = f"uvicorn responde HTTP em {host}"
    hint = (
        "Confirme que o uvicorn está instalado (`make install`) e que nenhum "
        "firewall ou antivírus bloqueia conexões locais em 127.0.0.1."
    )
    try:
        import uvicorn
    except ImportError:
        return CheckResult(name, False, hint)

    try:
        sock = bind_free_port(host)
    except OSError as error:
        return CheckResult(
            name, False, f"Não foi possível abrir uma porta ({error}). {hint}"
        )

    port = sock.getsockname()[1]
    config = uvicorn.Config(minimal_app, log_level="warning", lifespan="off")
    server = uvicorn.Server(config)
    thread = threading.Thread(
        target=server.run, kwargs={"sockets": [sock]}, daemon=True
    )
    thread.start()
    try:
        deadline = time.monotonic() + SERVER_START_TIMEOUT
        while not server.started and thread.is_alive() and time.monotonic() < deadline:
            time.sleep(0.05)
        if not server.started:
            return CheckResult(name, False, f"O servidor não iniciou a tempo. {hint}")
        try:
            status, body = fetch(f"http://{host}:{port}/")
        except Exception as error:
            return CheckResult(name, False, f"A requisição falhou ({error}). {hint}")
        if status != 200 or body != PING_BODY:
            return CheckResult(
                name, False, f"Resposta inesperada (status {status}). {hint}"
            )
        return CheckResult(f"{name} (porta {port})", True)
    finally:
        server.should_exit = True
        thread.join(timeout=SERVER_START_TIMEOUT)
        sock.close()


# --------------------------------------------------------------------------
# Execução
# --------------------------------------------------------------------------


def format_result(result: CheckResult) -> str:
    """Formata o resultado como `OK: ...` ou `FALHOU: ...` + orientação."""
    if result.ok:
        return f"OK: {result.name}"
    return f"FALHOU: {result.name}\n  Como corrigir: {result.hint}"


def run_checks(checks: list[Callable[[], CheckResult]]) -> int:
    """Executa as verificações em ordem e para na primeira falha.

    Devolve 0 se todas passam e 1 na primeira que falha.
    """
    for check in checks:
        result = check()
        print(format_result(result), flush=True)
        if not result.ok:
            return 1
    return 0


def main() -> int:
    """Ponto de entrada: roda as três verificações."""
    # Evita erro de codificação ao imprimir acentos em consoles antigos.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    return run_checks(
        [check_python_version, check_dependencies, check_uvicorn_serves_http]
    )


if __name__ == "__main__":
    sys.exit(main())
