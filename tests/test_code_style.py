"""Verificações de estilo de ``app/``: idioma, proporção de comentários e docstrings.

Valem só para ``app/``. As mensagens de ``scripts/`` ficam em português do Brasil.
"""

import ast
import io
import tokenize
from pathlib import Path

import pytest

APP_DIR = Path(__file__).resolve().parents[1] / "app"

# O prompt do LLM é dado de produto, em português do Brasil.
ASCII_STRINGS_EXEMPT = frozenset({"providers/prompts.py"})
MAX_COMMENT_RATIO = 0.20
MIN_LINES_FOR_RATIO = 15
MAX_MODULE_DOCSTRING_LINES = 6

DOC_NODE_TYPES = (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)


def is_ascii(text: str) -> bool:
    return text.isascii()


def docstring_expressions(tree: ast.AST) -> list[ast.Expr]:
    """Devolve os nós ``Expr`` que são docstring de módulo, classe ou função."""
    found: list[ast.Expr] = []
    for node in ast.walk(tree):
        if not isinstance(node, DOC_NODE_TYPES):
            continue
        first = node.body[0] if node.body else None
        if (
            isinstance(first, ast.Expr)
            and isinstance(first.value, ast.Constant)
            and isinstance(first.value.value, str)
        ):
            found.append(first)
    return found


def non_ascii_identifiers(source: str) -> list[str]:
    """Identificadores com caracteres fora do ASCII (nomes, atributos, argumentos)."""
    names: list[str | None] = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Name):
            names.append(node.id)
        elif isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
            names.append(node.name)
        elif isinstance(node, ast.arg):
            names.append(node.arg)
        elif isinstance(node, ast.Attribute):
            names.append(node.attr)
        elif isinstance(node, ast.keyword):
            names.append(node.arg)
        elif isinstance(node, ast.alias):
            names.extend([node.name, node.asname])
        elif isinstance(node, ast.ExceptHandler):
            names.append(node.name)
    return sorted({n for n in names if n and not is_ascii(n)})


def non_ascii_strings(source: str) -> list[str]:
    """Constantes ``str`` fora do ASCII que não são docstring."""
    tree = ast.parse(source)
    docstrings = {id(expr.value) for expr in docstring_expressions(tree)}
    return [
        node.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant)
        and isinstance(node.value, str)
        and id(node) not in docstrings
        and not is_ascii(node.value)
    ]


def comment_line_count(source: str) -> int:
    """Conta as linhas com comentário ``#`` (inclui comentário no fim da linha)."""
    tokens = tokenize.generate_tokens(io.StringIO(source).readline)
    return len({t.start[0] for t in tokens if t.type == tokenize.COMMENT})


def docstring_line_count(source: str) -> int:
    expressions = docstring_expressions(ast.parse(source))
    return sum((e.end_lineno or e.lineno) - e.lineno + 1 for e in expressions)


def comment_ratio(source: str) -> float:
    """Linhas de comentário e de docstring divididas pelo total de linhas."""
    total = len(source.splitlines())
    if total == 0:
        return 0.0
    return (comment_line_count(source) + docstring_line_count(source)) / total


def module_docstring_lines(source: str) -> int:
    """Linhas ocupadas pela docstring do módulo (0 quando não há)."""
    tree = ast.parse(source)
    for expr in docstring_expressions(tree):
        if tree.body and expr is tree.body[0]:
            return (expr.end_lineno or expr.lineno) - expr.lineno + 1
    return 0


def app_files() -> list[Path]:
    return sorted(p.relative_to(APP_DIR) for p in APP_DIR.rglob("*.py"))


def long_files() -> list[Path]:
    return [
        p
        for p in app_files()
        if len((APP_DIR / p).read_text(encoding="utf-8").splitlines())
        >= MIN_LINES_FOR_RATIO
    ]


def _read(relative: Path) -> str:
    return (APP_DIR / relative).read_text(encoding="utf-8")


@pytest.mark.parametrize("relative", app_files(), ids=lambda p: p.as_posix())
def test_identifiers_are_ascii(relative: Path) -> None:
    assert non_ascii_identifiers(_read(relative)) == []


@pytest.mark.parametrize(
    "relative",
    [p for p in app_files() if p.as_posix() not in ASCII_STRINGS_EXEMPT],
    ids=lambda p: p.as_posix(),
)
def test_strings_are_ascii(relative: Path) -> None:
    assert non_ascii_strings(_read(relative)) == []


@pytest.mark.parametrize("relative", long_files(), ids=lambda p: p.as_posix())
def test_comment_and_docstring_ratio_is_below_limit(relative: Path) -> None:
    assert comment_ratio(_read(relative)) < MAX_COMMENT_RATIO


@pytest.mark.parametrize("relative", app_files(), ids=lambda p: p.as_posix())
def test_module_docstring_is_short(relative: Path) -> None:
    assert module_docstring_lines(_read(relative)) <= MAX_MODULE_DOCSTRING_LINES


def test_style_checks_cover_app_files() -> None:
    assert len(app_files()) > 20
    assert long_files()


# Os testes abaixo provam que cada verificação pega uma violação sintética.


@pytest.mark.parametrize(
    "source",
    [
        "résumé = 1",
        "def função(): pass",
        "class Coleção: pass",
        "def f(opção): pass",
        "x.atributo_é = 1",
        "f(chave_é=1)",
        "import json as módulo",
        "try:\n    pass\nexcept Exception as exceção:\n    pass",
    ],
)
def test_identifier_check_catches_non_ascii(source: str) -> None:
    assert non_ascii_identifiers(source)


def test_identifier_check_accepts_ascii_names_with_accents_in_text() -> None:
    source = '# comentário\ndef f(x):\n    """Descrição."""\n    return x'
    assert non_ascii_identifiers(source) == []


@pytest.mark.parametrize(
    "source",
    [
        'x = "não"',
        'raise ValueError("inválido")',
        'f"valor {x} é"',
        'def f():\n    """Doc."""\n    return "ação"',
    ],
)
def test_string_check_catches_non_ascii(source: str) -> None:
    assert non_ascii_strings(source)


def test_string_check_ignores_docstrings_and_comments() -> None:
    source = (
        '"""Módulo."""\n'
        "# comentário em português: ação\n"
        "class A:\n"
        '    """Classe com acentuação."""\n'
        "    def f(self):\n"
        '        """Função com acentuação."""\n'
        '        return "ok"\n'
    )
    assert non_ascii_strings(source) == []


def test_string_check_does_not_treat_second_string_as_docstring() -> None:
    assert non_ascii_strings('"""Doc."""\n"segunda é string"\n')


def test_exempt_file_is_the_prompt_module() -> None:
    assert set(ASCII_STRINGS_EXEMPT) == {"providers/prompts.py"}
    assert non_ascii_strings(_read(Path("providers/prompts.py")))


def test_ratio_counts_comments_and_docstrings() -> None:
    source = '"""Doc."""\n# um\n# dois\nx = 1\n'
    assert comment_line_count(source) == 2
    assert docstring_line_count(source) == 1
    assert comment_ratio(source) == pytest.approx(3 / 4)


def test_ratio_catches_comment_heavy_file() -> None:
    source = "# a\n" * 5 + "x = 1\n" * 10
    assert comment_ratio(source) >= MAX_COMMENT_RATIO


def test_ratio_accepts_file_below_limit() -> None:
    source = "# a\n" * 2 + "x = 1\n" * 18
    assert comment_ratio(source) < MAX_COMMENT_RATIO


def test_comment_inside_string_is_not_a_comment() -> None:
    assert comment_line_count('x = "# not a comment"\n') == 0


def test_ratio_of_empty_source_is_zero() -> None:
    assert comment_ratio("") == 0.0


def test_module_docstring_line_count() -> None:
    long_doc = '"""' + "\n".join(f"linha {i}" for i in range(7)) + '\n"""\n'
    assert module_docstring_lines(long_doc) == 8
    assert module_docstring_lines(long_doc) > MAX_MODULE_DOCSTRING_LINES
    assert module_docstring_lines('"""Curta."""\nx = 1\n') == 1
    assert module_docstring_lines("x = 1\n") == 0


def test_function_docstring_is_not_module_docstring() -> None:
    source = 'def f():\n    """a\n    b\n    c\n    d\n    e\n    f\n    g\n    """\n'
    assert module_docstring_lines(source) == 0
