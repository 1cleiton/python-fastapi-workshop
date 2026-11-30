# Makefile da Summary_API (workshop Python + FastAPI).
#
# Alvos: install, run, check, test, lint, typecheck e help, mais os alvos de
# navegação entre as Steps (steps, start, done, next, prev, diff, cuttables,
# cut e cutall), que chamam scripts/step_nav.py.
# Compatível com GNU Make 3.81 ou superior (versão que acompanha o macOS):
# não usa .ONESHELL, $(file), $(let) nem outras funções mais recentes.
# As receitas usam sintaxe de shell POSIX (sh). No Windows, rode o make pelo
# Git Bash, onde o sh, o grep e o awk já estão disponíveis.

# Alvo executado quando o usuário digita apenas `make`.
.DEFAULT_GOAL := help

# --- Configuração ---------------------------------------------------------

# Porta do uvicorn. Para mudar: make run PORT=9000
PORT ?= 8000

# Versão mínima do Python, usada na validação e nas mensagens de erro.
MIN_PYTHON_MAJOR := 3
MIN_PYTHON_MINOR := 11
MIN_PYTHON := $(MIN_PYTHON_MAJOR).$(MIN_PYTHON_MINOR)

# Diretório do ambiente virtual.
VENV := .venv

# Detecta o sistema operacional para escolher o caminho correto do ambiente
# virtual: .venv/Scripts no Windows e .venv/bin em macOS e Linux.
# A variável de ambiente OS vale Windows_NT no Windows (inclusive no Git Bash).
ifeq ($(OS),Windows_NT)
  VENV_BIN := $(VENV)/Scripts
  VENV_PY := $(VENV_BIN)/python.exe
  # No Windows o instalador do Python registra o comando `python`.
  PYTHON ?= python
else
  VENV_BIN := $(VENV)/bin
  VENV_PY := $(VENV_BIN)/python
  # Em macOS e Linux o comando recomendado é `python3`.
  PYTHON ?= python3
endif

.PHONY: help install run check test lint typecheck require-venv \
	steps start done next prev diff cuttables cut cutall

# --- Alvos públicos -------------------------------------------------------

help: ## Lista os alvos disponíveis
	@echo "Alvos disponíveis:"
	@grep -E '^[a-zA-Z_-]+:.*## ' $(MAKEFILE_LIST) | \
		awk 'BEGIN {FS = ":.*## "} {printf "  %-10s %s\n", $$1, $$2}'

install: ## Cria o .venv, instala as dependências e prepara o .env
	@command -v $(PYTHON) >/dev/null 2>&1 || { \
		echo "ERRO: o comando '$(PYTHON)' não foi encontrado. Instale o Python $(MIN_PYTHON) ou superior (https://www.python.org/downloads/)."; \
		exit 1; }
	@# Valida a versão do Python antes de criar qualquer coisa.
	@$(PYTHON) -c "import sys; v = sys.version_info; ok = v >= ($(MIN_PYTHON_MAJOR), $(MIN_PYTHON_MINOR)); ok or print('ERRO: Python %d.%d.%d encontrado, mas o projeto exige Python $(MIN_PYTHON) ou superior.' % v[:3], file=sys.stderr); sys.exit(0 if ok else 1)"
	@# Caminho recomendado: uv. Alternativa: python -m venv + pip.
	@if command -v uv >/dev/null 2>&1; then \
		echo "Usando uv para criar o $(VENV) e instalar as dependências..."; \
		if [ ! -f $(VENV_PY) ]; then uv venv $(VENV) --python $(PYTHON) || exit 1; fi; \
		uv pip install --python $(VENV_PY) -e ".[dev]" || exit 1; \
	else \
		echo "uv não encontrado. Usando python -m venv e pip..."; \
		$(PYTHON) -m venv $(VENV) || exit 1; \
		$(VENV_PY) -m pip install -e ".[dev]" || exit 1; \
	fi
	@# Copia o modelo de configuração só se o .env ainda não existir,
	@# para nunca sobrescrever chaves que a pessoa já preencheu.
	@if [ -f .env ]; then \
		echo ".env já existe e foi preservado."; \
	else \
		cp .env.example .env && echo ".env criado a partir de .env.example."; \
	fi
	@echo "Instalação concluída. Próximo passo: make check"

run: ## Inicia a API com recarga automática (PORT=8000 por padrão)
	@if [ ! -f $(VENV_PY) ]; then \
		echo "ERRO: o ambiente virtual $(VENV) não existe. Execute 'make install' primeiro."; \
		exit 1; \
	fi
	@if [ ! -f app/main.py ]; then \
		echo "ERRO: app/main.py ainda não existe. Ele é criado na Live 1 (rode 'make done N=1' para ver o resultado)."; \
		exit 1; \
	fi
	$(VENV_PY) -m uvicorn app.main:create_app --factory --reload --port $(PORT)

check: require-venv ## Verifica se o ambiente está pronto para a aula
	$(VENV_PY) scripts/check_env.py

test: require-venv ## Roda os testes com pytest
	$(VENV_PY) -m pytest
lint: require-venv ## Analisa o código com ruff
	$(VENV_PY) -m ruff check .
typecheck: require-venv ## Verifica os tipos com mypy
	$(VENV_PY) -m mypy

# --- Navegação entre as Steps ---------------------------------------------
# Wrappers de scripts/step_nav.py. Usam o Python do sistema ($(PYTHON)), não o
# do .venv, para funcionar antes do `make install`.
# Parâmetros: N (1 a 3) e FILE (arquivo cortável), ex.: make cut N=3 FILE=...
steps: ## Lista as tags das Steps e marca a atual
	@$(PYTHON) scripts/step_nav.py steps
start: ## Vai para o início da Step N (make start N=2)
	@$(PYTHON) scripts/step_nav.py start $(N)
done: ## Vai para o resultado da Step N (make done N=2)
	@$(PYTHON) scripts/step_nav.py done $(N)
next: ## Vai para a próxima tag em outro commit
	@$(PYTHON) scripts/step_nav.py next
prev: ## Volta para a tag anterior em outro commit
	@$(PYTHON) scripts/step_nav.py prev
diff: ## Mostra o que muda na Step N (make diff N=2)
	@$(PYTHON) scripts/step_nav.py diff $(N)
cuttables: ## Lista os arquivos cortáveis da Step N (make cuttables N=3)
	@$(PYTHON) scripts/step_nav.py cuttables $(N)
cut: ## Traz um arquivo cortável da Step N (make cut N=3 FILE=...)
	@$(PYTHON) scripts/step_nav.py cut $(N) $(FILE)
cutall: ## Traz todos os arquivos cortáveis da Step N (make cutall N=3)
	@$(PYTHON) scripts/step_nav.py cutall $(N)

# --- Alvos internos -------------------------------------------------------

# Falha com orientação clara quando o ambiente virtual ainda não foi criado.
require-venv:
	@if [ ! -f $(VENV_PY) ]; then \
		echo "ERRO: o ambiente virtual $(VENV) não existe. Execute 'make install' primeiro."; \
		exit 1; \
	fi
