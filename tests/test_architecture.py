"""Regras de dependência entre as camadas de ``app/``, verificadas por AST.

Nenhum módulo é importado: o teste só lê o código-fonte. Os imports dentro de
funções e de blocos ``TYPE_CHECKING`` também contam.
"""

import ast
import sys
from dataclasses import dataclass
from pathlib import Path

import pytest

APP_DIR = Path(__file__).resolve().parents[1] / "app"
ROOT_PACKAGE = "app"

CONCRETE_PROVIDERS = (
    "app.providers.gemini",
    "app.providers.flow",
    "app.providers.flow_wire",
    "app.providers.fake",
    "app.providers.factory",
)


@dataclass(frozen=True)
class LayerRule:
    """Regra de uma camada. ``None`` em ``allowed_*`` significa sem restrição."""

    allowed_external: tuple[str, ...] | None = None
    allowed_project: tuple[str, ...] | None = None
    forbidden: tuple[str, ...] = ()


# O core usa starlette.types e starlette.datastructures no middleware ASGI:
# é a exceção documentada no design.
CORE = LayerRule(
    allowed_external=(
        "pydantic",
        "pydantic_settings",
        "starlette.types",
        "starlette.datastructures",
    ),
    allowed_project=("app.core",),
)
SCHEMAS = LayerRule(allowed_external=("pydantic",), allowed_project=("app.schemas",))
PROVIDERS = LayerRule(forbidden=("fastapi", "starlette", "app.api", "app.services"))
SERVICES = LayerRule(
    allowed_project=("app.providers.base", "app.schemas", "app.core", "app.services"),
    forbidden=(
        "fastapi",
        "starlette",
        "httpx",
        "app.providers.flow",
        "app.providers.flow_wire",
    ),
)
ROUTES = LayerRule(
    allowed_project=("app.services", "app.schemas", "app.api.deps", "app.api.errors"),
    forbidden=(*CONCRETE_PROVIDERS, "httpx"),
)
API_OTHER = LayerRule(forbidden=(*CONCRETE_PROVIDERS, "httpx"))
# Só o deps.py liga a factory; os providers concretos ficam atrás dela.
DEPS = LayerRule(
    forbidden=(
        "app.providers.gemini",
        "app.providers.flow",
        "app.providers.flow_wire",
        "app.providers.fake",
    )
)

LAYER_RULES = {
    "core": CORE,
    "schemas": SCHEMAS,
    "providers": PROVIDERS,
    "services": SERVICES,
}

SECRET_ACCESS_ALLOWED = frozenset({"providers/gemini.py", "providers/flow.py"})
SETTINGS_GETTER_ALLOWED = frozenset({"core/config.py", "core/__init__.py", "main.py"})


def module_name(relative: Path) -> tuple[str, bool]:
    """Devolve o nome pontuado do módulo e se o arquivo é um ``__init__``."""
    parts = [ROOT_PACKAGE, *relative.with_suffix("").parts]
    is_package = parts[-1] == "__init__"
    return ".".join(parts[:-1] if is_package else parts), is_package


def imported_names(source: str, module: str, is_package: bool = False) -> list[str]:
    """Lista os nomes importados, com imports relativos já resolvidos."""
    package = module if is_package else module.rpartition(".")[0]
    names: list[str] = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            names.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            parts = package.split(".")
            base = parts[: len(parts) - (node.level - 1)] if node.level else []
            if node.module:
                base = [*base, *node.module.split(".")]
            origin = ".".join(base)
            names.extend(
                origin if alias.name == "*" else f"{origin}.{alias.name}"
                for alias in node.names
            )
    return names


def matches(name: str, prefix: str) -> bool:
    return name == prefix or name.startswith(prefix + ".")


def rule_violations(rule: LayerRule, names: list[str]) -> list[str]:
    """Devolve os imports que a regra da camada não permite."""
    found: list[str] = []
    for name in names:
        root = name.partition(".")[0]
        if root in sys.stdlib_module_names:
            continue
        if any(matches(name, prefix) for prefix in rule.forbidden):
            found.append(name)
            continue
        allowed = (
            rule.allowed_project if root == ROOT_PACKAGE else rule.allowed_external
        )
        if allowed is not None and not any(matches(name, p) for p in allowed):
            found.append(name)
    return found


def rule_for(relative: Path) -> LayerRule | None:
    """Escolhe a regra pelo caminho. ``main.py`` e ``lifespan.py`` não têm regra."""
    parts = relative.parts
    if parts[0] == "api" and len(parts) > 1:
        if parts[1] == "routes":
            return ROUTES
        return DEPS if relative.name == "deps.py" else API_OTHER
    return LAYER_RULES.get(parts[0])


def references(source: str, name: str) -> list[int]:
    """Linhas que usam ``name`` como variável, atributo ou nome importado."""
    lines: list[int] = []
    for node in ast.walk(ast.parse(source)):
        if (
            (isinstance(node, ast.Name) and node.id == name)
            or (isinstance(node, ast.Attribute) and node.attr == name)
            or (isinstance(node, ast.alias) and node.name.split(".")[-1] == name)
        ):
            lines.append(getattr(node, "lineno", 0))
    return lines


def app_files() -> list[Path]:
    return sorted(p.relative_to(APP_DIR) for p in APP_DIR.rglob("*.py"))


def _read(relative: Path) -> str:
    return (APP_DIR / relative).read_text(encoding="utf-8")


@pytest.mark.parametrize(
    "relative",
    [p for p in app_files() if rule_for(p) is not None],
    ids=lambda p: p.as_posix(),
)
def test_layer_import_rules(relative: Path) -> None:
    rule = rule_for(relative)
    assert rule is not None
    module, is_package = module_name(relative)
    names = imported_names(_read(relative), module, is_package)
    assert rule_violations(rule, names) == []


def test_every_layer_has_python_files() -> None:
    layers = {p.parts[0] for p in app_files() if len(p.parts) > 1}
    assert {"api", "core", "providers", "schemas", "services"} <= layers


@pytest.mark.parametrize("relative", app_files(), ids=lambda p: p.as_posix())
def test_get_secret_value_only_in_gemini_and_flow_providers(relative: Path) -> None:
    if relative.as_posix() in SECRET_ACCESS_ALLOWED:
        return
    assert references(_read(relative), "get_secret_value") == []


@pytest.mark.parametrize("relative", app_files(), ids=lambda p: p.as_posix())
def test_get_settings_only_in_config_core_init_and_main(relative: Path) -> None:
    if relative.as_posix() in SETTINGS_GETTER_ALLOWED:
        return
    assert references(_read(relative), "get_settings") == []


def test_gemini_provider_uses_get_secret_value() -> None:
    assert references(_read(Path("providers/gemini.py")), "get_secret_value")


def test_flow_provider_uses_get_secret_value() -> None:
    assert references(_read(Path("providers/flow.py")), "get_secret_value")


@pytest.mark.parametrize(
    "relative",
    [Path("providers/flow.py"), Path("providers/flow_wire.py")],
    ids=lambda p: p.as_posix(),
)
def test_flow_modules_do_not_import_web_or_upper_layers(relative: Path) -> None:
    module, is_package = module_name(relative)
    names = imported_names(_read(relative), module, is_package)
    banned = ("fastapi", "starlette", "app.api", "app.services")
    assert [n for n in names if any(matches(n, b) for b in banned)] == []


# Os testes abaixo provam que cada verificação pega uma violação sintética.


def violations_for(layer_file: str, source: str) -> list[str]:
    relative = Path(layer_file)
    rule = rule_for(relative)
    assert rule is not None
    module, is_package = module_name(relative)
    return rule_violations(rule, imported_names(source, module, is_package))


@pytest.mark.parametrize(
    ("layer_file", "source", "expected"),
    [
        (
            "core/x.py",
            "from app.services.summary import SummaryService",
            "app.services",
        ),
        ("core/x.py", "import httpx", "httpx"),
        ("core/x.py", "from starlette.responses import Response", "starlette"),
        ("schemas/x.py", "from app.core.config import Settings", "app.core"),
        ("schemas/x.py", "import fastapi", "fastapi"),
        ("providers/x.py", "from fastapi import FastAPI", "fastapi"),
        ("providers/x.py", "from starlette.types import Scope", "starlette"),
        ("providers/x.py", "from app.api.deps import SettingsDep", "app.api"),
        ("providers/x.py", "from app.services.summary import SummaryService", "app"),
        ("services/x.py", "from fastapi import Depends", "fastapi"),
        ("services/x.py", "import httpx", "httpx"),
        ("services/x.py", "from app.providers.gemini import GeminiProvider", "gemini"),
        ("services/x.py", "from app.providers.fake import FakeProvider", "fake"),
        (
            "services/x.py",
            "from app.providers.factory import build_provider",
            "factory",
        ),
        (
            "api/routes/x.py",
            "from app.providers.gemini import GeminiProvider",
            "gemini",
        ),
        (
            "api/routes/x.py",
            "from app.providers.factory import build_provider",
            "factory",
        ),
        ("api/routes/x.py", "import httpx", "httpx"),
        ("api/errors.py", "import httpx", "httpx"),
        ("services/x.py", "from app.providers.flow import FlowProvider", "flow"),
        (
            "services/x.py",
            "from app.providers.flow_wire import ChatMessage",
            "flow_wire",
        ),
        ("api/routes/x.py", "from app.providers.flow import FlowProvider", "flow"),
        (
            "api/routes/x.py",
            "from app.providers.flow_wire import ChatCompletionResponse",
            "flow_wire",
        ),
        ("api/deps.py", "from app.providers.fake import FakeProvider", "fake"),
        ("api/deps.py", "from app.providers.flow import FlowProvider", "flow"),
        ("api/deps.py", "from app.providers.flow_wire import ChatMessage", "flow_wire"),
    ],
)
def test_rule_catches_synthetic_violation(
    layer_file: str, source: str, expected: str
) -> None:
    found = violations_for(layer_file, source)
    assert found
    assert any(expected in name for name in found)


@pytest.mark.parametrize(
    ("layer_file", "source"),
    [
        ("core/x.py", "from app.core.config import Settings"),
        ("core/x.py", "from starlette.types import Scope"),
        ("core/x.py", "from pydantic_settings import BaseSettings"),
        ("schemas/x.py", "from pydantic import BaseModel"),
        (
            "providers/x.py",
            "import httpx\nfrom app.core.security import redact_secrets",
        ),
        ("services/x.py", "from app.providers.base import LLMProvider"),
        ("api/routes/x.py", "from app.api.deps import SummaryServiceDep"),
        (
            "api/deps.py",
            "from app.providers.factory import build_provider\nimport httpx",
        ),
    ],
)
def test_rule_accepts_allowed_imports(layer_file: str, source: str) -> None:
    assert violations_for(layer_file, source) == []


def test_imports_inside_functions_and_type_checking_are_checked() -> None:
    source = (
        "from typing import TYPE_CHECKING\n"
        "if TYPE_CHECKING:\n"
        "    from fastapi import FastAPI\n"
        "def f():\n"
        "    import httpx\n"
    )
    assert violations_for("services/x.py", source) == ["fastapi.FastAPI", "httpx"]


def test_relative_imports_are_resolved() -> None:
    source = "from ..api import deps\nfrom . import base\nfrom .gemini import X"
    found = imported_names(source, "app.providers.x")
    assert found == ["app.api.deps", "app.providers.base", "app.providers.gemini.X"]
    assert violations_for("providers/x.py", source) == ["app.api.deps"]


def test_import_of_submodule_through_package_is_checked() -> None:
    found = violations_for("services/x.py", "from app.providers import gemini")
    assert found == ["app.providers.gemini"]


@pytest.mark.parametrize(
    "source",
    [
        "key = settings.api_key.get_secret_value()",
        "from x import get_secret_value",
        "value = get_secret_value",
    ],
)
def test_reference_check_catches_synthetic_use(source: str) -> None:
    assert references(source, "get_secret_value") == [1]


@pytest.mark.parametrize(
    "source",
    [
        "from app.core.config import get_settings",
        "settings = get_settings()",
        "import app.core as core\nsettings = core.get_settings()",
    ],
)
def test_reference_check_catches_get_settings(source: str) -> None:
    assert references(source, "get_settings")


def test_reference_check_ignores_other_names() -> None:
    assert (
        references("x = get_settings_cached()\ny = 'get_settings'", "get_settings")
        == []
    )
