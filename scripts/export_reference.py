"""Exporta o projeto de referência: o conteúdo da tag `step-3-done` num diretório.

O projeto de referência tem o mesmo conteúdo da `step-3-done` e pode ser
publicado como repositório separado. Este script usa `git archive` para extrair
a árvore da tag, sem o histórico e sem a pasta `.git`, e depois confirma que o
diretório exportado é idêntico à árvore da tag.

Uso:
    python scripts/export_reference.py DESTINO [--tag step-3-done] [--repo RAIZ]

O diretório de destino precisa não existir ou estar vazio, para que o script
nunca sobrescreva arquivos existentes. Usa apenas a biblioteca padrão.

Códigos de saída: 0 em caso de sucesso, 1 em qualquer falha (com mensagem
`ERRO: ...` no stderr).
"""

from __future__ import annotations

import argparse
import hashlib
import io
import os
import shutil
import subprocess
import sys
import tarfile
from dataclasses import dataclass
from pathlib import Path

# Tag cuja árvore é o projeto de referência.
DEFAULT_TAG = "step-3-done"

# Raiz do repositório, relativa a este arquivo (scripts/ -> raiz).
DEFAULT_REPO = Path(__file__).resolve().parent.parent

# Modos de entrada de `git ls-tree` que exigem tratamento especial.
MODE_SYMLINK = "120000"
MODE_SUBMODULE = "160000"
MODE_EXECUTABLE = "100755"


class ExportError(Exception):
    """Falha esperada, cuja mensagem é mostrada diretamente à pessoa usuária."""


@dataclass(frozen=True)
class TreeEntry:
    """Uma entrada de arquivo da árvore da tag (saída de `git ls-tree -r`)."""

    mode: str
    object_id: str
    path: str


def run_git(repo: Path, *args: str) -> bytes:
    """Executa `git` em `repo` e devolve o stdout em bytes.

    Levanta ExportError com o stderr do git se o comando falhar, ou se o
    executável `git` não estiver instalado.
    """
    try:
        proc = subprocess.run(
            ["git", "-C", str(repo), *args],
            capture_output=True,
            check=False,
        )
    except FileNotFoundError as exc:
        raise ExportError("o comando `git` não foi encontrado no PATH.") from exc
    if proc.returncode != 0:
        detalhe = proc.stderr.decode("utf-8", errors="replace").strip()
        raise ExportError(f"`git {' '.join(args)}` falhou: {detalhe}")
    return proc.stdout


def ensure_repository(repo: Path) -> None:
    """Confirma que `repo` é uma pasta dentro de um repositório Git."""
    if not repo.is_dir():
        raise ExportError(f"a pasta do repositório não existe: {repo}")
    try:
        run_git(repo, "rev-parse", "--git-dir")
    except ExportError as exc:
        raise ExportError(
            f"{repo} não é um repositório Git (ainda não foi feito `git init`?)."
        ) from exc


def ensure_tag_exists(repo: Path, tag: str) -> None:
    """Falha com mensagem clara se a tag não existir no repositório."""
    try:
        run_git(repo, "rev-parse", "--verify", "--quiet", f"refs/tags/{tag}^{{commit}}")
    except ExportError as exc:
        raise ExportError(
            f"a tag `{tag}` não existe em {repo}. "
            "Crie a tag (veja as tarefas de commit e tag do plano) antes de exportar."
        ) from exc


def prepare_destination(dest: Path) -> bool:
    """Valida o destino e o cria se necessário.

    O destino precisa não existir ou ser um diretório vazio. Devolve True se o
    diretório foi criado por este script (e pode ser removido em caso de falha).
    """
    if dest.exists():
        if not dest.is_dir():
            raise ExportError(f"o destino existe e não é um diretório: {dest}")
        if any(dest.iterdir()):
            raise ExportError(
                f"o diretório de destino não está vazio: {dest}. "
                "Informe um diretório novo ou vazio para não sobrescrever arquivos."
            )
        return False
    dest.mkdir(parents=True)
    return True


def extract_archive(repo: Path, tag: str, dest: Path) -> None:
    """Gera `git archive` da tag e extrai o conteúdo em `dest`."""
    data = run_git(repo, "archive", "--format=tar", tag)
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:") as tar:
        # O filtro "data" (Python 3.11.4+) bloqueia caminhos fora do destino.
        if hasattr(tarfile, "data_filter"):
            tar.extractall(dest, filter="data")
        else:  # pragma: no cover - Python 3.11 anterior ao 3.11.4
            for member in tar.getmembers():
                alvo = (dest / member.name).resolve()
                if dest.resolve() not in (alvo, *alvo.parents):
                    raise ExportError(f"entrada insegura no arquivo: {member.name}")
            tar.extractall(dest)


def list_tree(repo: Path, tag: str) -> list[TreeEntry]:
    """Lista todos os arquivos da árvore da tag, com modo e id do objeto."""
    saida = run_git(repo, "ls-tree", "-r", "-z", "--full-tree", tag)
    entradas: list[TreeEntry] = []
    for registro in saida.split(b"\0"):
        if not registro:
            continue
        meta, _, caminho = registro.partition(b"\t")
        modo, _tipo, object_id = meta.decode("ascii").split(" ")
        entradas.append(TreeEntry(modo, object_id, caminho.decode("utf-8")))
    return entradas


def blob_id(data: bytes, algorithm: str) -> str:
    """Calcula o id de blob do Git (hash de `blob <tamanho>\\0<conteúdo>`)."""
    h = hashlib.new(algorithm)
    h.update(b"blob %d\0" % len(data))
    h.update(data)
    return h.hexdigest()


def object_hash_algorithm(repo: Path) -> str:
    """Devolve o algoritmo de hash dos objetos do repositório (sha1 ou sha256)."""
    formato = run_git(repo, "rev-parse", "--show-object-format").decode().strip()
    return "sha256" if formato == "sha256" else "sha1"


def list_exported_files(dest: Path) -> set[str]:
    """Lista os caminhos (com `/`) de arquivos e links do diretório exportado."""
    encontrados: set[str] = set()
    for raiz, subdirs, arquivos in os.walk(dest):
        base = Path(raiz)
        # Links simbólicos para diretórios aparecem em `subdirs`; contam como arquivo.
        for nome in list(subdirs):
            if (base / nome).is_symlink():
                subdirs.remove(nome)
                arquivos.append(nome)
        for nome in arquivos:
            encontrados.add((base / nome).relative_to(dest).as_posix())
    return encontrados


def verify_export(repo: Path, tag: str, dest: Path) -> list[str]:
    """Compara o diretório exportado com a árvore da tag.

    Confere que o conjunto de caminhos é o mesmo, que o conteúdo de cada
    arquivo gera o mesmo id de objeto do Git, que links simbólicos apontam para
    o mesmo alvo e que o bit de execução é preservado. Devolve a lista de
    diferenças encontradas (vazia se o diretório é idêntico à tag).
    """
    algoritmo = object_hash_algorithm(repo)
    entradas = list_tree(repo, tag)
    diferencas: list[str] = []

    # Submódulos viram diretórios vazios no `git archive`; não há conteúdo a comparar.
    esperados = {e.path for e in entradas if e.mode != MODE_SUBMODULE}
    exportados = list_exported_files(dest)
    for caminho in sorted(esperados - exportados):
        diferencas.append(f"ausente no diretório exportado: {caminho}")
    for caminho in sorted(exportados - esperados):
        diferencas.append(f"sobrando no diretório exportado: {caminho}")

    for entrada in entradas:
        if entrada.mode == MODE_SUBMODULE or entrada.path not in exportados:
            continue
        arquivo = dest / entrada.path
        if entrada.mode == MODE_SYMLINK:
            conteudo = os.readlink(arquivo).encode("utf-8")
        else:
            conteudo = arquivo.read_bytes()
            executavel = os.access(arquivo, os.X_OK)
            if executavel != (entrada.mode == MODE_EXECUTABLE):
                diferencas.append(f"bit de execução diferente: {entrada.path}")
        if blob_id(conteudo, algoritmo) != entrada.object_id:
            diferencas.append(f"conteúdo diferente da tag: {entrada.path}")
    return diferencas


def export_reference(repo: Path, tag: str, dest: Path) -> int:
    """Exporta a tag para `dest`, verifica o resultado e devolve o nº de arquivos."""
    ensure_repository(repo)
    ensure_tag_exists(repo, tag)
    criado = prepare_destination(dest)
    try:
        extract_archive(repo, tag, dest)
        diferencas = verify_export(repo, tag, dest)
    except BaseException:
        if criado:
            shutil.rmtree(dest, ignore_errors=True)
        raise
    if diferencas:
        if criado:
            shutil.rmtree(dest, ignore_errors=True)
        detalhe = "\n  - ".join(diferencas)
        raise ExportError(
            f"o diretório exportado difere da tag `{tag}`:\n  - {detalhe}"
        )
    return len(list_tree(repo, tag))


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Lê os argumentos de linha de comando."""
    parser = argparse.ArgumentParser(
        description="Exporta o projeto de referência (step-3-done) para um diretório.",
    )
    parser.add_argument("dest", type=Path, help="diretório de destino (novo ou vazio)")
    parser.add_argument(
        "--tag", default=DEFAULT_TAG, help=f"tag a exportar (padrão: {DEFAULT_TAG})"
    )
    parser.add_argument(
        "--repo",
        type=Path,
        default=DEFAULT_REPO,
        help="raiz do repositório Git (padrão: raiz deste projeto)",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """Ponto de entrada: exporta, verifica e imprime o resultado."""
    args = parse_args(argv)
    dest = args.dest.resolve()
    try:
        total = export_reference(args.repo.resolve(), args.tag, dest)
    except ExportError as exc:
        print(f"ERRO: {exc}", file=sys.stderr)
        return 1
    print(f"OK: {total} arquivos da tag `{args.tag}` exportados para {dest}")
    print("OK: o diretório exportado é idêntico à árvore da tag")
    return 0


if __name__ == "__main__":
    sys.exit(main())
