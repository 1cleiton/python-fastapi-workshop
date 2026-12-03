# Workshop Python + FastAPI: da API à integração com LLM

Repositório modelo do workshop "Python + FastAPI na prática: da API à integração com LLM". Este README está em português do Brasil e usa apenas texto. Nenhuma informação depende só de imagem ou de cor.

## Sumário

1. Objetivo e termos usados
2. Pré-requisitos
3. Preparação antes da aula: `make install` e `make check`
4. Instalação por sistema operacional
5. Comandos do dia a dia: `make run`, `make test`, `make lint` e `make typecheck`
6. Mapa de etapas, tags e branches (inclui o orçamento de tempo e o passo a passo)
7. Como navegar entre as etapas
8. Política de tags imutáveis
9. Arquivos que mudam por Step
10. Estrutura de pastas, camadas e fluxo de uma requisição
11. Plano B: `LLM_PROVIDER=fake`
12. Exemplos com `curl` e a página `/docs`
13. Como criar a chave do Gemini
14. Como adicionar um provider
15. Idioma do código e do material
16. Solução de problemas

## 1. Objetivo e termos usados

Neste workshop você constrói, ao longo de três Lives, uma API resumidora de textos com FastAPI e Pydantic:

- Live 1: primeira API e Pydantic (`GET /health` e `POST /summaries`).
- Live 2: configuração com `pydantic-settings` e logs em JSON com `request_id`.
- Live 3: integração com um LLM (modelo de linguagem) por trás de uma interface (`Protocol`), com testes que não usam rede.

O repositório é um modelo para você clonar e acompanhar a aula no seu computador. Ele tem uma tag Git de início e uma de fim para cada etapa. Se você se perder durante a aula, volte ao ponto certo com um único comando (seção 7).

### 1.1 Termos usados neste repositório

Estes termos aparecem neste README, nos comentários do código e nas mensagens dos scripts. Cada um é definido aqui, antes de ser usado.

| Termo | Significado |
|---|---|
| Summary_API | Nome da aplicação FastAPI do projeto. Na documentação, aparece também como "SummaryAPI". É criada por `create_app()`, em `app/main.py`. |
| Step | Uma das três etapas do workshop. Cada Step corresponde a uma Live (Step 1 = Live 1, e assim por diante). |
| Start_Tag | Tag `step-N-start`: o ponto de partida da Step N. |
| Done_Tag | Tag `step-N-done`: o resultado da Step N. |
| Arquivo essencial | Arquivo que o palestrante digita ao vivo em uma Step. No código e nos scripts, também aparece como "essential item". |
| Arquivo cortável | Arquivo que o palestrante pode mostrar pronto, em vez de digitar, quando o tempo aperta. Todos os arquivos de teste são cortáveis. Ele existe somente na Done_Tag da sua Step, e você o traz para a sua cópia com `make cut` ou `make cutall` (seção 7). No código, aparece como "cuttable item". |
| Arquivo modificado | Arquivo que existe na Start_Tag e na Done_Tag com conteúdo diferente. O palestrante digita só a diferença. |
| Projeto de referência | O conteúdo da `step-3-done`. O script `scripts/export_reference.py` o exporta para um diretório, sem o histórico do Git. |
| Manifest | O arquivo `scripts/tags_manifest.json`. Lista as seis tags e, por Step, os arquivos essenciais, cortáveis e modificados. |
| Verifier | O script `scripts/verify_tags.py`. Confere as seis tags com base no Manifest. É uma ferramenta do palestrante. |
| Provider | Classe que fala com um LLM. Neste projeto há três: `GeminiProvider` (real, API do Gemini), `FlowProvider` (real, API de chat do Flow, com `LLM_PROVIDER=flow`) e `FakeProvider` (simulado, sem rede). |
| Factory de providers | A função `build_provider`, que escolhe o provider a partir de `LLM_PROVIDER` (`gemini`, `flow` ou `fake`). |
| `API_KEY` | Variável de ambiente com a chave do provider escolhido (Gemini ou Flow). Substitui a antiga `GEMINI_API_KEY`. |
| `MODEL` | Variável de ambiente com o nome do modelo do provider escolhido. Substitui a antiga `GEMINI_MODEL`. Não tem valor padrão. |
| Cliente HTTP compartilhado | Um único `httpx.AsyncClient`, criado quando a API inicia e fechado quando ela encerra, usado pelas chamadas ao provider. |
| Sample_Text | Um dos três textos de exemplo do diretório `samples/`. |

## 2. Pré-requisitos

| Item | Versão ou observação | Como conferir |
|---|---|---|
| Python | 3.11 ou superior | `python3 --version` (macOS e Linux) ou `python --version` (Windows) |
| Git | qualquer versão recente | `git --version` |
| `uv` | recomendado: é o caminho mais rápido e simples | `uv --version` |
| `make` | recomendado: os alvos do `Makefile` são o jeito mais curto de rodar tudo. Sem `make`, use os comandos equivalentes da seção 4.4 | `make --version` |

O `uv` é o caminho recomendado de instalação. Se você não tiver o `uv`, o `make install` usa automaticamente `python -m venv` e `pip`, que é a alternativa.

## 3. Preparação antes da aula: `make install` e `make check`

Faça estes passos antes da aula, na raiz do repositório:

```
git clone https://github.com/1cleiton/python-fastapi-workshop.git
cd python-fastapi-workshop
git fetch --tags
make install
make check
```

O branch de partida do repositório é o `master`. Ele aponta para a `step-1-start`, então quem clona começa no ponto certo.

O que cada comando faz:

- `make install` cria o ambiente virtual `.venv`, instala as dependências de execução e as de desenvolvimento (o extra `dev` do `pyproject.toml`, uma única vez para todas as etapas) e copia `.env.example` para `.env` somente se o `.env` ainda não existir. Se o `.env` já existe, ele é preservado.
- `make check` verifica três coisas e imprime uma linha por verificação:
  1. a versão do Python é 3.11 ou superior;
  2. as dependências do `pyproject.toml` estão instaladas;
  3. o `uvicorn` sobe uma aplicação mínima em `127.0.0.1` e responde a uma requisição HTTP.

Quando tudo está certo, cada verificação imprime uma linha começando com `OK:` e o comando termina sem erro. Se algo falhar, aparece uma linha começando com `FALHOU:` com o nome da verificação e uma orientação de como corrigir.

O `make check` funciona em todas as tags, inclusive na `step-1-start`, porque não depende do arquivo `app/main.py`.

O arquivo `.env` é ignorado pelo Git. Nunca coloque chaves reais no `.env.example`, porque ele é versionado.

Para ver todos os alvos disponíveis, rode `make help`.

## 4. Instalação por sistema operacional

### 4.1 Python, Git e `uv`

Windows:

- Python: instale a versão 3.11 ou superior em <https://www.python.org/downloads/>. Marque a opção "Add python.exe to PATH" no instalador.
- Git: instale o Git for Windows em <https://git-scm.com/download/win>. Ele inclui o Git Bash.
- `uv`: no PowerShell, rode `powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"`. Alternativa: `winget install --id=astral-sh.uv`.

macOS:

- Python: instale a versão 3.11 ou superior em <https://www.python.org/downloads/> ou com `brew install python`.
- Git: rode `git --version`. Se não estiver instalado, o macOS oferece instalar as Command Line Tools.
- `uv`: rode `curl -LsSf https://astral.sh/uv/install.sh | sh` ou `brew install uv`.

Linux:

- Python e Git pelo gerenciador de pacotes da sua distribuição. Exemplo no Debian e Ubuntu: `sudo apt install python3 python3-venv git`.
- `uv`: rode `curl -LsSf https://astral.sh/uv/install.sh | sh`.

Com o `uv` instalado, você também pode obter o Python com `uv python install 3.12`.

Depois de instalar qualquer ferramenta, feche e abra o terminal para que o `PATH` seja atualizado.

### 4.2 Como obter o `make`

Windows:

- Use o Git Bash (instalado com o Git) ou o WSL. Os alvos do `Makefile` usam comandos de shell POSIX, então rode o `make` pelo Git Bash ou pelo WSL, e não pelo PowerShell ou pelo `cmd`.
- O Git for Windows não inclui o `make`. Para instalá-lo, abra o PowerShell e rode uma destas opções: `winget install ezwinports.make`, `choco install make` ou `scoop install make`. Depois, abra um novo Git Bash e confirme com `make --version`.
- No WSL (Ubuntu), rode `sudo apt install make`.
- Se o seu computador não permite instalar programas (por exemplo, máquina corporativa), não se preocupe: use os comandos equivalentes sem `make` da seção 4.4.

macOS:

- Rode `xcode-select --install` para instalar as Command Line Tools, que incluem o `make`.
- Alternativa: `brew install make`. Com o Homebrew, o comando se chama `gmake`.

Linux:

- Debian e Ubuntu: `sudo apt install make`.
- Fedora: `sudo dnf install make`.
- Arch: `sudo pacman -S make`.

### 4.3 Caminho recomendado (`uv`) e alternativa (`venv` + `pip`)

Caminho recomendado: `uv`. Com o `uv` instalado, o `make install` cria o `.venv` com `uv venv` e instala as dependências com `uv pip install`.

Alternativa: `venv` + `pip`. Se o `uv` não estiver instalado, o `make install` cria o `.venv` com `python -m venv` e instala com `pip`. Você não precisa fazer nada diferente: o `Makefile` escolhe sozinho.

### 4.4 Comandos equivalentes sem `make`

Use esta tabela se você não conseguir instalar o `make`. Rode os comandos na raiz do repositório.

O Python do ambiente virtual fica em `.venv/bin/python` no macOS e no Linux, e em `.venv\Scripts\python.exe` no Windows. Nos exemplos abaixo, os comandos do Windows usam o PowerShell.

| Alvo | macOS e Linux | Windows (PowerShell) |
|---|---|---|
| `make install` com `uv` | `uv venv .venv --python python3` e depois `uv pip install --python .venv/bin/python -e ".[dev]"` | `uv venv .venv --python python` e depois `uv pip install --python .venv\Scripts\python.exe -e ".[dev]"` |
| `make install` com `venv` + `pip` | `python3 -m venv .venv` e depois `.venv/bin/python -m pip install -e ".[dev]"` | `python -m venv .venv` e depois `.venv\Scripts\python.exe -m pip install -e ".[dev]"` |
| Criar o `.env` (somente se ainda não existir) | `cp -n .env.example .env` | `if (-not (Test-Path .env)) { Copy-Item .env.example .env }` |
| `make check` | `.venv/bin/python scripts/check_env.py` | `.venv\Scripts\python.exe scripts\check_env.py` |
| `make run` | `.venv/bin/python -m uvicorn app.main:create_app --factory --reload --port 8000` | `.venv\Scripts\python.exe -m uvicorn app.main:create_app --factory --reload --port 8000` |
| `make test` | `.venv/bin/python -m pytest` | `.venv\Scripts\python.exe -m pytest` |
| `make lint` | `.venv/bin/python -m ruff check .` | `.venv\Scripts\python.exe -m ruff check .` |
| `make typecheck` | `.venv/bin/python -m mypy` | `.venv\Scripts\python.exe -m mypy` |

Observações sobre os equivalentes:

- Para usar outra porta, troque `8000` pelo número desejado. Com `make`, use `make run PORT=9000`.
- O `--factory` é necessário: `create_app` é uma função que cria a aplicação, e não uma variável `app`. Por isso importar `app.main` não lê o `.env` nem abre conexões.
- `app/main.py` só existe a partir da `step-1-done`. Antes disso, o `make run` termina com uma mensagem explicando que o arquivo é criado na Live 1.
- Os comandos de navegação entre as etapas (seção 7) chamam `scripts/step_nav.py` com o Python do sistema. Sem `make`, rode `python3 scripts/step_nav.py steps` (ou `python scripts/step_nav.py steps` no Windows), `python3 scripts/step_nav.py done 2` e assim por diante.

## 5. Comandos do dia a dia: `make run`, `make test`, `make lint` e `make typecheck`

| Comando | O que faz |
|---|---|
| `make run` | Inicia a API com `uvicorn app.main:create_app --factory --reload` em `http://127.0.0.1:8000`. Use `make run PORT=9000` para trocar a porta. Para parar, pressione `Ctrl+C`. |
| `make test` | Roda o `pytest` com o ambiente `.venv`. Os testes não usam rede nem chaves de API e não leem o seu `.env`. |
| `make lint` | Roda `ruff check .` com o ambiente `.venv`. |
| `make typecheck` | Roda o `mypy` (modo estrito) sobre `app/`, para conferir os tipos. |
| `make check` | Verifica o ambiente (seção 3). |
| `make help` | Lista os alvos disponíveis, inclusive os de navegação da seção 7. |

Se o `make run` informar que o ambiente virtual não existe, rode `make install` primeiro.

## 6. Mapa de etapas, tags e branches

O histórico do repositório é linear. As tags aparecem nesta ordem: `step-1-start`, `step-1-done`, `step-2-start`, `step-2-done`, `step-3-start`, `step-3-done`.

A Start_Tag de uma Step aponta para o mesmo commit da Done_Tag da Step anterior. Por isso `step-2-start` e `step-1-done` são o mesmo commit, e `step-3-start` e `step-2-done` também. O repositório tem quatro commits e seis tags:

| Commit | Conteúdo | Tags |
|---|---|---|
| A | Andaime do repositório: Makefile, scripts, dependências, textos de exemplo e pastas vazias | `step-1-start` |
| B | Live 1: primeira API e Pydantic | `step-1-done`, `step-2-start` |
| C | Live 2: configuração e logs em JSON | `step-2-done`, `step-3-start` |
| D | Live 3: integração com LLM | `step-3-done` |

| Step | Live | Start_Tag | Done_Tag | Resultado esperado na Done_Tag |
|---|---|---|---|---|
| Step 1 | Live 1: primeira API e Pydantic | `step-1-start` | `step-1-done` | A API sobe com `make run`. `GET /health` responde 200 com `{"status":"ok"}`. `POST /summaries` valida o corpo com Pydantic e devolve um resumo fixo, com `provider` igual a `"fixed"` e `justification` igual a `null`. Um corpo inválido devolve 422. |
| Step 2 | Live 2: configuração e logs em JSON | `step-2-start` | `step-2-done` | A configuração (`service_name`, `environment` e `log_level`) vem do ambiente e do `.env`. Os logs saem em uma linha JSON por registro, com `request_id` por requisição. O cabeçalho `X-Request-ID` é reaproveitado quando vem na requisição e devolvido na resposta. |
| Step 3 | Live 3: integração com LLM | `step-3-start` | `step-3-done` | `POST /summaries` chama o provider escolhido em `LLM_PROVIDER` (`gemini` ou `fake`) e devolve os seis campos do contrato. Erros do provider viram 429, 502 ou 504 com um `error_code`. `make test` roda todos os testes, sem rede. O conteúdo é idêntico ao do projeto de referência. |

Em todas as seis tags, `make install`, `make check`, `make lint`, `make typecheck` e `make test` passam. Em todas elas, o `Makefile`, os `scripts/` e o `pyproject.toml` são os mesmos.

### 6.1 Branches do repositório

| Branch | Para que serve |
|---|---|
| `master` | Ponto de partida de quem clona: aponta para a `step-1-start`, o andaime sem código de aplicação. O repositório não usa `main`. |
| `develop` | Branch de trabalho do palestrante. Tem o histórico linear completo, com as seis tags. |

As etapas não são branches separados: cada etapa é um par de tags no mesmo histórico (`step-N-start` e `step-N-done`). Para ir a uma etapa, use `make start N=<número>` ou `make done N=<número>` (seção 7). Para continuar o seu trabalho a partir dela, crie um branch seu com `git switch -c <nome> step-N-done`.

### 6.2 Orçamento de tempo (resumo)

As Lives têm 22, 18 e 20 minutos. O que o palestrante digita ao vivo (arquivos essenciais e a diferença dos arquivos modificados) é escolhido para caber nesse tempo. O restante é cortável e é mostrado pronto, rodando `make cutall` e `make test`. Os números abaixo são estimativas a ensaiar, em minutos:

| Live | Tempo da Live | Digitado ao vivo | Mostrado pronto |
|---|---|---|---|
| Live 1 | 22 | 22 (verificar o ambiente, `create_app` e `/health`, Swagger, schemas, `POST /summaries` com resposta fixa e o 422) | os testes são opcionais e ficam fora da conta |
| Live 2 | 18 | 15 (`Settings`, `core/__init__.py`, formatter JSON e a ligação em `main.py`) | 3 (`log_setup.py` e `request_id.py`) |
| Live 3 | 20 | 20 (interface do provider, `GeminiProvider`, factory, campos de LLM em `Settings`, serviço, dependências e erros) | até 6 (schemas, `FakeProvider`, prompt, segurança, `lifespan` e testes, em sequência) |

A Live 2 e a Live 3 estão no limite. Se o ensaio estourar, o primeiro candidato a virar arquivo cortável é `app/services/summary.py`, depois `app/api/errors.py`. Isso se muda no Manifest, sem alterar o código.

### 6.3 Passo a passo para executar, etapa por etapa

Rode tudo na raiz do repositório, depois de `make install` e `make check` (seção 3). Para trocar de etapa, guarde antes as suas alterações locais (seção 7.3).

**Step 1 (Live 1): primeira API e Pydantic**

1. `make start N=1` mostra o ponto de partida: só as pastas, com `__init__.py` vazios, sem código de aplicação. `make test` já passa (ele roda os testes dos scripts).
2. Acompanhe a aula criando os cinco arquivos essenciais da Step 1 (seção 9.1). Quando o tempo permitir, traga os testes com `make cutall N=1` e rode `make test`.
3. Para pular direto para o resultado: `make done N=1`.
4. `make run` e, em outro terminal, `curl http://127.0.0.1:8000/health` (resposta `{"status":"ok"}`). Abra também <http://127.0.0.1:8000/docs>.
5. Envie um `POST /summaries` (seção 12.2) e veja o resumo fixo. Envie um corpo inválido (seção 12.3) e veja o 422.

**Step 2 (Live 2): configuração e logs em JSON**

1. `make start N=2` (é o mesmo commit da `step-1-done`). Ainda não existem `config.py`, `log_formatter.py`, `log_setup.py` nem `request_id.py`.
2. Acompanhe a aula criando `app/core/config.py` e `app/core/log_formatter.py` e alterando `app/main.py` e `app/core/__init__.py`. Traga `log_setup.py` e `request_id.py` com `make cutall N=2` e ligue-os em `app/main.py`.
3. Para pular direto para o resultado: `make done N=2`.
4. `make run`. Cada linha de log sai como JSON, com `service`, `environment` e `request_id`.
5. Mude `LOG_LEVEL` ou `ENV` no `.env`, reinicie a API e compare.

**Step 3 (Live 3): integração com LLM**

1. `make start N=3` (é o mesmo commit da `step-2-done`). A pasta `app/providers/` só tem o `__init__.py`.
2. Acompanhe a aula criando os seis arquivos essenciais da Step 3 (seção 9.3) e alterando os arquivos modificados. Traga os arquivos cortáveis com `make cutall N=3` (a ordem já respeita as dependências entre eles).
3. Para pular direto para o resultado: `make done N=3`.
4. Sem chave, deixe `LLM_PROVIDER=fake` (seção 11). Com chave, siga a seção 13.
5. `make run`, envie um `POST /summaries` e confira o campo `provider`. `make test` roda todos os testes, sem rede.

**Depois da aula**

- Para continuar por conta própria: `git switch -c meu-projeto step-3-done`.
- Para ver o que mudou em qualquer etapa: `make diff N=<número>`.

## 7. Como navegar entre as etapas

### 7.1 Comandos do Makefile

Estes comandos trocam o repositório de tag e se recusam a trocar se houver alterações locais não salvas (seção 7.3). Eles nunca descartam alterações: não usam `git reset --hard`, `git clean` nem `git checkout --force`. Cada um imprime uma linha curta com a tag em que o repositório ficou.

| Comando | O que faz |
|---|---|
| `make steps` | Lista as seis tags em ordem, marca a posição atual com `->` e mostra o commit de cada uma. Quando duas tags apontam para o mesmo commit, as duas aparecem marcadas. |
| `make start N=2` | Vai para o início da Step N (`step-N-start`). |
| `make done N=2` | Vai para o resultado da Step N (`step-N-done`). |
| `make next` | Vai para a próxima tag que aponte para um commit diferente do atual. Na `step-3-done`, avisa que não há tag depois e não altera nada. |
| `make prev` | Volta para a tag anterior que aponte para um commit diferente do atual. Na `step-1-start`, avisa que não há tag antes e não altera nada. |
| `make diff N=2` | Mostra o que muda na Step N, entre `step-N-start` e `step-N-done`. |
| `make cuttables N=3` | Lista os arquivos cortáveis da Step N, lidos do Manifest. |
| `make cut N=3 FILE=<caminho>` | Traz um arquivo cortável da `step-N-done` para a sua árvore de trabalho. Só aceita caminhos listados por `make cuttables`. |
| `make cutall N=3` | Traz todos os arquivos cortáveis da Step N, na ordem do Manifest. Serve para quando o tempo apertou. |

`N` vai de 1 a 3. Se faltar ou estiver fora desse intervalo, o comando termina com uma mensagem de uso e um exemplo.

### 7.2 Trazer um arquivo cortável para a Start_Tag

Um arquivo cortável não existe na Start_Tag. Para trazê-lo da Done_Tag, o `make cut` executa por baixo:

```
git checkout step-N-done -- <caminho>
```

Exemplo, na `step-3-start`:

```
git checkout step-3-done -- app/providers/fake.py
```

Você pode usar o comando do Git diretamente com qualquer arquivo, mas o `make cut` confere o caminho contra o Manifest. O arquivo chega à sua árvore de trabalho já marcado para commit (`git status` mostra o arquivo como novo).

### 7.3 Guardar alterações locais antes de trocar de tag

O Git recusa trocar de tag se isso sobrescrever arquivos que você alterou, e os comandos `start`, `done`, `next` e `prev` recusam a troca por conta própria. Antes de trocar, guarde o seu trabalho:

- Guardar temporariamente com `git stash`:
  - `git stash push -u -m "meu trabalho"` guarda as alterações, inclusive arquivos novos.
  - `git stash list` mostra o que está guardado.
  - `git stash pop` devolve as alterações depois que você voltar ao ponto desejado.
- Ou guardar em um branch: `git switch -c <nome>`, seguido de `git add` e `git commit`. Depois, volte com `make done N=<número>`.

O arquivo `.env` é ignorado pelo Git, então a troca de tag não apaga as suas chaves.

### 7.4 Voltar ao fim de uma etapa e ver o código em texto

Para ver o estado do repositório no fim da etapa N, rode `make done N=<número>` (ou `git checkout step-N-done`). O Git avisa que você está em "detached HEAD". Isso é normal: você está olhando para um ponto fixo do histórico.

Se as tags não aparecem, rode `git fetch --tags` e tente de novo.

Para ler, em texto, tudo o que muda em uma etapa, rode `make diff N=<número>` (ou `git diff step-N-start step-N-done`). Para ver só os nomes dos arquivos, use `git diff --stat step-N-start step-N-done`. É uma alternativa à tela compartilhada: você lê o código no seu próprio ritmo.

## 8. Política de tags imutáveis

As tags `step-N-start` e `step-N-done` não são movidas depois de publicadas. Isso garante que todas as pessoas vejam o mesmo código ao usar `git checkout step-N-done`.

Se for necessário corrigir algo depois da publicação, a correção é publicada como uma nova versão, documentada nesta seção, e nunca movendo uma tag existente em silêncio.

Correções publicadas:

- Republicação das seis tags pela refatoração do modelo: as seis tags (`step-1-start`, `step-1-done`, `step-2-start`, `step-2-done`, `step-3-start` e `step-3-done`) foram republicadas, com o histórico reescrito, antes do workshop. O motivo é que a refatoração mudou o repositório inteiro: a estrutura de pastas passou a ser em camadas (`api`, `services`, `providers`, `schemas` e `core`), `POST /summaries` ganhou um novo contrato de resposta (os seis campos `text`, `summary`, `max_words`, `word_count`, `provider` e `justification`) e o código passou a usar nomes em inglês, com comentários em português. Além disso, cada Step passou a conter só o código dela, e os arquivos cortáveis passaram a existir somente na Done_Tag. Nada disso cabia em uma correção pontual.
- Provider Flow e variáveis `API_KEY` e `MODEL`: as mudanças da spec `flow-provider-and-generic-envs` (o `FlowProvider` e a troca de `GEMINI_API_KEY` e `GEMINI_MODEL` por `API_KEY` e `MODEL`) ficam em commits acima da `step-3-done`, no branch `develop`. Nenhuma das seis tags foi movida, apagada ou recriada. O conteúdo das tags continua com os nomes `GEMINI_API_KEY` e `GEMINI_MODEL`: quem usa `make start`, `make done` ou `git checkout` em uma tag vê esses nomes no `.env.example`, em `Settings` e nos testes. As seções deste README descrevem os nomes novos (`API_KEY` e `MODEL`), que valem no `develop`. Se você estiver em uma tag, use os nomes antigos no `.env`.
- O que fazer se você clonou o repositório antes da republicação: atualize as tags com `git fetch --tags --force`. Sem o `--force`, o Git mantém as tags antigas, porque elas apontam para commits diferentes. Se você continuou a partir de uma tag antiga em um branch seu, esse branch continua com o histórico antigo. Para ver a diferença, rode `git diff <hash-antigo> step-N-done`. O mais simples é criar um branch novo a partir da tag atual: `git switch -c <nome> step-N-done`.

## 9. Arquivos que mudam por Step

Estas tabelas listam o que muda entre a Start_Tag e a Done_Tag de cada Step. A coluna "Tipo" informa se o item é um arquivo essencial (digitado ao vivo), cortável (mostrado pronto, quando o tempo aperta) ou modificado (existe na Start_Tag e muda na Done_Tag). Os termos estão definidos na seção 1.1. A lista de cada Step também sai de `make cuttables N=<número>`.

Os arquivos cortáveis não existem na Start_Tag. Eles chegam com `make cut` ou `make cutall` (seção 7), e `git diff step-N-start step-N-done` os mostra como arquivos novos.

### 9.1 Step 1 (Live 1): `step-1-start` até `step-1-done`

| Arquivo | Mudança | Tipo |
|---|---|---|
| `app/main.py` | Novo: `create_app()`, que cria o `FastAPI` e inclui os routers. | Essencial |
| `app/api/routes/health.py` | Novo: `GET /health`, em um `APIRouter` com `tags`. | Essencial |
| `app/schemas/health.py` | Novo: `HealthResponse`. | Essencial |
| `app/schemas/summary.py` | Novo: `SummaryRequest` e `SummaryResponse` com `Field` e `StringConstraints`. | Essencial |
| `app/api/routes/summaries.py` | Novo: `POST /summaries` com `prefix`, `tags` e resposta fixa. Um corpo inválido devolve 422. | Essencial |
| `tests/conftest.py` | Novo: cliente HTTP assíncrono dos testes. | Cortável |
| `tests/test_health.py` | Novo: testes de `GET /health`. | Cortável |
| `tests/test_summaries.py` | Novo: testes de `POST /summaries`, com o 422. | Cortável |
| `tests/test_schemas.py` | Novo: testes dos schemas. | Cortável |

### 9.2 Step 2 (Live 2): `step-2-start` até `step-2-done`

| Arquivo | Mudança | Tipo |
|---|---|---|
| `app/core/config.py` | Novo: `Settings` (só `service_name`, `environment` e `log_level`) e `get_settings()`. | Essencial |
| `app/core/log_formatter.py` | Novo: `JsonLogFormatter`, que escreve uma linha JSON por registro. | Essencial |
| `app/core/log_setup.py` | Novo: instala o formatter nos loggers, inclusive nos do `uvicorn`. | Cortável |
| `app/core/request_id.py` | Novo: o `request_id` da requisição e o `RequestIdMiddleware`. | Cortável |
| `tests/test_settings.py` | Novo: testes de `Settings`. | Cortável |
| `tests/test_log_formatter.py` | Novo: testes do formatter. | Cortável |
| `tests/test_request_id.py` | Novo: testes do `request_id`. | Cortável |
| `app/main.py` | Alterado: `create_app(settings)` instala o logging e liga o middleware. | Modificado |
| `app/core/__init__.py` | Alterado: reexporta `Settings` e `get_settings`. | Modificado |
| `tests/conftest.py` | Alterado: a fixture cria a aplicação com `Settings` em memória. | Modificado |

### 9.3 Step 3 (Live 3): `step-3-start` até `step-3-done`

| Arquivo | Mudança | Tipo |
|---|---|---|
| `app/providers/base.py` | Novo: `LLMProvider` (`Protocol`), `LLMError` e `CompletionResult`. | Essencial |
| `app/providers/gemini.py` | Novo: `GeminiProvider`, assíncrono. | Essencial |
| `app/providers/factory.py` | Novo: `build_provider`, que escolhe o provider por um mapa. | Essencial |
| `app/services/summary.py` | Novo: `SummaryService`, com a medição, o `word_count` e os logs da chamada. | Essencial |
| `app/api/deps.py` | Novo: dependências encadeadas com `Annotated` e `Depends`. | Essencial |
| `app/api/errors.py` | Novo: o mapa de erros e o handler que converte `LLMError` em HTTP. | Essencial |
| `app/schemas/llm.py` | Novo: `LLMOutput` e o schema de resposta enviado ao Gemini. | Cortável |
| `app/schemas/errors.py` | Novo: `ErrorResponse`. | Cortável |
| `app/core/security.py` | Novo: `redact_secrets`, que remove chaves de textos de erro. | Cortável |
| `app/providers/gemini_wire.py` | Novo: modelos Pydantic do corpo da API do Gemini. | Cortável |
| `app/providers/prompts.py` | Novo: o prompt do LLM. | Cortável |
| `app/providers/fake.py` | Novo: `FakeProvider`, o resumo simulado sem rede. | Cortável |
| `app/lifespan.py` | Novo: cria e fecha o cliente HTTP compartilhado. | Cortável |
| `tests/test_summary_service.py` | Novo: testes do `SummaryService`. | Cortável |
| `tests/test_errors.py` | Novo: testes do mapeamento de erros. | Cortável |
| `tests/test_gemini_provider.py` | Novo: testes do `GeminiProvider`, com a rede simulada. | Cortável |
| `tests/test_fake_provider.py` | Novo: testes do `FakeProvider`. | Cortável |
| `tests/test_security.py` | Novo: testes de `redact_secrets`. | Cortável |
| `tests/test_architecture.py` | Novo: confere as regras de importação entre as camadas. | Cortável |
| `tests/test_code_style.py` | Novo: confere o idioma e a proporção de comentários de `app/`. | Cortável |
| `app/main.py` | Alterado: liga o `lifespan` e o handler de erros. | Modificado |
| `app/core/config.py` | Alterado: acrescenta os campos de LLM e a validação da chave. | Modificado |
| `app/api/routes/summaries.py` | Alterado: a rota passa a chamar o `SummaryService`. | Modificado |
| `.env.example` | Alterado: acrescenta as variáveis de LLM. | Modificado |
| `tests/conftest.py` | Alterado: a fixture entra no `lifespan` e troca o provider. | Modificado |
| `tests/test_settings.py` | Alterado: acrescenta os testes dos campos de LLM. | Modificado |
| `tests/test_summaries.py` | Alterado: testa o contrato completo e cada categoria de erro. | Modificado |

Como os campos de LLM de `Settings` têm valor padrão, um `.env` criado na Step 2 continua válido na Step 3.

## 10. Estrutura de pastas, camadas e fluxo de uma requisição

### 10.1 Estrutura de pastas

Esta é a estrutura da `step-3-done`. As pastas já existem, vazias, desde a `step-1-start`.

```
app/
  main.py               create_app(): monta a aplicação
  lifespan.py           cria e fecha o cliente HTTP compartilhado
  api/                  camada HTTP
    deps.py             dependências: SettingsDep, ProviderDep, SummaryServiceDep
    errors.py           ERROR_MAP e handler de LLMError
    routes/
      health.py         GET /health
      summaries.py      POST /summaries
  services/             regras de negócio
    summary.py          SummaryService
  providers/            integração com LLM
    base.py             LLMProvider, CompletionResult, LLMError
    gemini.py           GeminiProvider (API real)
    gemini_wire.py      modelos do corpo da API do Gemini
    fake.py             FakeProvider (simulado, sem rede)
    factory.py          build_provider
    prompts.py          prompt do LLM
  schemas/              modelos Pydantic
    summary.py          SummaryRequest, SummaryResponse
    llm.py              LLMOutput e o schema enviado ao Gemini
    errors.py           ErrorResponse
    health.py           HealthResponse
  core/                 configuração, logs e segurança
    config.py           Settings, get_settings
    log_formatter.py    JsonLogFormatter
    log_setup.py        instala o logging em JSON
    request_id.py       request_id e RequestIdMiddleware
    security.py         redact_secrets
scripts/                ferramentas: check_env, step_nav, verify_tags, export_reference e o Manifest
samples/                três textos de exemplo
tests/                  testes (rodam sem rede e sem o seu .env)
```

### 10.2 Camadas e dependências

| Camada | Responsabilidade | Pode depender de | Não pode importar |
|---|---|---|---|
| `api` | HTTP: rotas, dependências e conversão de erros | `services`, `schemas` | classes concretas de provider e `httpx` (nas rotas) |
| `services` | Regras de negócio do resumo | `providers` (só a interface), `schemas`, `core` | `fastapi`, `starlette` |
| `providers` | Conversa com o LLM | `core`, `schemas` | `fastapi`, `starlette`, `api`, `services` |
| `schemas` | Modelos Pydantic | só o Pydantic | qualquer outra camada |
| `core` | Configuração, logs, `request_id` e segurança | biblioteca padrão e Pydantic | qualquer outra camada |

Um teste automatizado (`tests/test_architecture.py`) confere essas regras. A exceção documentada é `core/request_id.py`, que usa tipos do `starlette` por ser um middleware ASGI.

### 10.3 Fluxo de uma requisição `POST /summaries`

1. O `RequestIdMiddleware` define o `request_id` da requisição (reaproveita um `X-Request-ID` válido) e o devolve no cabeçalho da resposta.
2. A rota recebe o corpo e o FastAPI o valida com `SummaryRequest`. Se for inválido, responde 422 sem chamar nenhum provider.
3. O FastAPI resolve `SummaryServiceDep` em cadeia: `Settings`, depois o cliente HTTP compartilhado, depois o provider (`build_provider`) e, por fim, o `SummaryService`.
4. A rota chama `SummaryService.summarize(text, max_words)` e devolve o `SummaryResponse`. Ela não tem `try/except`, não mede tempo e não monta logs.
5. O serviço chama `provider.complete(text, max_words)`, mede a latência, conta as palavras do resumo, normaliza a `justification` e escreve os logs da chamada.
6. Se o provider falha, o serviço registra o erro e relança `LLMError`. O handler de `api/errors.py` converte a categoria em 429, 502 ou 504 com um `ErrorResponse`.

Resumindo o caminho de ida: rota -> serviço -> provider.

### 10.4 Configuração

As variáveis do `.env.example` (e do seu `.env`) são lidas por `Settings`:

| Variável | Para que serve | Padrão |
|---|---|---|
| `SERVICE_NAME` | Nome do serviço nos logs em JSON. | `summary-api` |
| `ENV` | Ambiente de execução, por exemplo `dev` ou `prod`. | `dev` |
| `LOG_LEVEL` | Nível de log: `DEBUG`, `INFO`, `WARNING`, `ERROR` ou `CRITICAL`. | `INFO` |
| `LLM_PROVIDER` | Provider usado nos resumos: `fake`, `gemini` ou `flow`. Maiúsculas, minúsculas e espaços nas pontas são ignorados. A partir da Step 3. | `fake` |
| `API_KEY` | Chave do provider escolhido (Gemini ou Flow). Obrigatória com `LLM_PROVIDER=gemini` ou `LLM_PROVIDER=flow`. Deixe vazia no `.env.example`. Com `fake`, pode ficar vazia. A partir da Step 3. | vazia |
| `MODEL` | Nome do modelo do provider escolhido. Obrigatório com `LLM_PROVIDER=gemini` ou `LLM_PROVIDER=flow`, porque o modelo de um provider não serve para o outro. Com `fake`, pode ficar vazio. A partir da Step 3. | vazio (sem modelo padrão) |
| `LLM_TIMEOUT_SECONDS` | Tempo máximo, em segundos, de cada chamada ao LLM. A partir da Step 3. | `10` |

`API_KEY` e `MODEL` valem para qualquer provider real: para trocar de provider, mude só `LLM_PROVIDER`, `API_KEY` e `MODEL`. O `.env.example` traz, em comentários, exemplos de valores de `MODEL` para cada provider.

Aviso de migração: se o seu `.env` ainda tem `GEMINI_API_KEY` e `GEMINI_MODEL`, renomeie as duas variáveis para `API_KEY` e `MODEL`, mantendo os valores. Os nomes antigos não têm alias de compatibilidade: a API os ignora, e com `LLM_PROVIDER=gemini` ela falha ao iniciar citando `API_KEY`.

Um valor inválido em `LOG_LEVEL` ou `LLM_PROVIDER`, ou uma `API_KEY` ou `MODEL` vazios com `LLM_PROVIDER=gemini` ou `LLM_PROVIDER=flow`, faz a API falhar ao iniciar, com uma mensagem clara.

## 11. Plano B: `LLM_PROVIDER=fake`

Se você não conseguir criar uma chave, se a sua rede bloquear o acesso ao Gemini ou se o limite de uso acabar, use o modo simulado. O `FakeProvider` devolve um resumo sem acessar a rede e sem precisar de chave.

O `.env.example` já vem com este valor, então o `.env` criado por `make install` já está no modo simulado:

```
LLM_PROVIDER=fake
```

Confira o valor no seu `.env`. Se você alterou para `gemini`, volte para `fake` e reinicie a API com `make run`.

Detalhes do modo simulado:

- O resumo é formado pelas primeiras `max_words` palavras do texto e é sempre o mesmo para a mesma entrada.
- Quando o texto é cortado, `justification` diz que o resumo é simulado e truncado. Esta é uma regra só do `FakeProvider` (veja a seção 12.5).
- O código é o mesmo usado nos testes, então o que você vê na aula e o que o `make test` valida são iguais.
- Você termina a Live 3 normalmente, mesmo sem chave.

O modo simulado só é usado a partir da Step 3. Nas Steps 1 e 2, a API não chama nenhum LLM.

## 12. Exemplos com `curl` e a página `/docs`

Primeiro inicie a API em um terminal, com `make run`. Em outro terminal, rode os exemplos. Eles usam a porta padrão 8000. No Windows, use o Git Bash, ou escreva `curl.exe` em vez de `curl` no PowerShell (no PowerShell, `curl` é outro comando).

As respostas abaixo foram obtidas na `step-3-done` com `LLM_PROVIDER=fake`. Na `step-1-done` e na `step-2-start`, o resumo é fixo e `provider` é `"fixed"`.

### 12.1 `GET /health`

```
curl http://127.0.0.1:8000/health
```

Resposta esperada, com status 200:

```
{"status":"ok"}
```

### 12.2 `POST /summaries`: os seis campos da resposta

```
curl -X POST http://127.0.0.1:8000/summaries -H "Content-Type: application/json" -d '{"text": "FastAPI é um framework moderno para criar APIs com Python.", "max_words": 40}'
```

Resposta esperada, com status 200:

```
{"text":"FastAPI é um framework moderno para criar APIs com Python.","summary":"FastAPI é um framework moderno para criar APIs com Python.","max_words":40,"word_count":10,"provider":"fake","justification":null}
```

Os seis campos, nesta ordem:

| Campo | O que é |
|---|---|
| `text` | O texto recebido, sem espaços no começo e no fim. |
| `summary` | O resumo. |
| `max_words` | O limite de palavras pedido. |
| `word_count` | A quantidade de palavras do `summary`, contada pela própria API. |
| `provider` | Quem gerou o resumo: `fake` ou `gemini` (ou `fixed`, nas Steps 1 e 2). |
| `justification` | Uma frase explicando por que o resumo pode ser pouco efetivo, ou `null` quando ele é adequado (seção 12.5). |

Os limites do corpo são: `text` de 1 a 5000 caracteres (depois de remover os espaços das pontas) e `max_words` de 5 a 200, com padrão 40.

Para usar um dos textos de `samples/`, monte o corpo JSON com o texto do arquivo. O comando abaixo funciona igual em Windows, macOS e Linux (use `python3` no lugar de `python` no macOS e no Linux, ou o Python de `.venv`). Ele grava o arquivo dentro de `.venv`, que o Git ignora, para você não versionar o arquivo sem querer:

```
python -c "import json; open('.venv/payload.json', 'w', encoding='utf-8').write(json.dumps({'text': open('samples/horta-urbana.txt', encoding='utf-8').read(), 'max_words': 15}))"
```

Depois envie o corpo:

```
curl -X POST http://127.0.0.1:8000/summaries -H "Content-Type: application/json" -d @.venv/payload.json
```

Com `max_words` igual a 15 e `LLM_PROVIDER=fake`, a resposta tem este formato (o campo `text` foi abreviado aqui com `...`; na resposta real ele traz o texto inteiro):

```
{"text":"Uma horta urbana fictícia, chamada Quintal Verde, ... compartilhar o que aprendeu com novas comunidades.","summary":"Uma horta urbana fictícia, chamada Quintal Verde, ocupa um terreno antes abandonado no centro de","max_words":15,"word_count":15,"provider":"fake","justification":"Simulated summary, truncated to the word limit."}
```

Para trocar o arquivo, troque `horta-urbana.txt` por `biblioteca-de-bairro.txt` ou `transporte-por-bicicleta.txt`. Use somente esses Sample_Texts em testes com LLM.

### 12.3 Erro de validação (422)

Em macOS, Linux e Git Bash:

```
curl -X POST http://127.0.0.1:8000/summaries -H "Content-Type: application/json" -d '{"text": "Um texto curto", "max_words": "dez"}'
```

Resposta esperada, com status 422 e a lista padrão de erros do FastAPI:

```
{"detail":[{"type":"int_parsing","loc":["body","max_words"],"msg":"Input should be a valid integer, unable to parse string as an integer","input":"dez"}]}
```

O mesmo acontece com `text` vazio ou só com espaços, com `max_words` fora de 5 a 200 e com um campo ausente. Nesses casos nenhum provider é chamado. No PowerShell, grave o JSON em um arquivo e use `-d @arquivo.json`, por causa das aspas.

### 12.4 Erro do provider (`error_code`)

Quando o provider falha, a API responde com o corpo `ErrorResponse`: um `error_code` estável e uma `message` em inglês. O `error_code` é a categoria da falha, e o status HTTP vem do mapa `ERROR_MAP` em `app/api/errors.py`:

| Categoria (`error_code`) | Status | Quando acontece |
|---|---|---|
| `rate_limit` | 429 | O provider recusou por excesso de uso (limite do plano gratuito). |
| `upstream` | 502 | O provider devolveu um erro, uma resposta inválida ou fora do formato esperado (por exemplo, uma chave inválida). |
| `timeout` | 504 | O provider não respondeu dentro de `LLM_TIMEOUT_SECONDS`. |

Exemplo do corpo de uma resposta 429:

```
{"error_code":"rate_limit","message":"The LLM provider rate limit was reached. Try again in a few seconds."}
```

Os outros dois têm o mesmo formato: `{"error_code":"upstream","message":"The LLM provider returned an invalid response."}` (502) e `{"error_code":"timeout","message":"The LLM provider did not respond in time."}` (504). Escreva o seu código cliente com base no `error_code`, e não no texto da mensagem. O corpo do erro nunca traz o texto enviado, o resumo, a chave de API nem trechos da resposta bruta do provider. O detalhe técnico fica só nos logs, sem o texto de entrada.

O `FakeProvider` não falha quando você o usa pela API. Para ver um `error_code` de verdade, use o Gemini com uma chave inválida (resposta 502) ou rode `make test`, que simula cada categoria.

### 12.5 O campo `justification` e a regra de não truncar

Com um provider real, o resumo nunca é truncado. O limite `max_words` é um pedido feito ao LLM, e não uma regra que a API impõe cortando o texto. O prompt orienta o modelo a preservar o contexto principal dentro do limite.

O campo `justification` informa quando o limite não foi suficiente:

- O modelo preenche `justification` quando o limite de palavras, a falta de contexto no texto ou outro motivo torna o resumo pouco efetivo. Ela chega à resposta sem alteração.
- Quando o resumo é adequado, `justification` é `null`. Uma justificativa vazia ou só com espaços também vira `null`.
- Se o resumo vier com mais palavras que `max_words`, a API o devolve sem alteração, informa o valor real em `word_count` e escreve um aviso (nível WARNING) no log, só com `word_count` e `max_words`. A API não repete a chamada ao provider por causa do tamanho.

A exceção é o `FakeProvider`, que existe para testes e demonstração: ele corta o texto nas primeiras `max_words` palavras e avisa isso em `justification`.

### 12.6 Alternativa: a página `/docs`

Se preferir não usar o `curl`, abra <http://127.0.0.1:8000/docs> no navegador. Essa página interativa lista os endpoints, mostra o contrato dos campos, com descrição e exemplo, e deixa você testar as requisições com o botão "Try it out". Ela é gerada automaticamente a partir dos tipos do código. O contrato em JSON está em <http://127.0.0.1:8000/openapi.json>.

## 13. Como criar a chave do Gemini

Você só precisa da chave para usar o provider real, a partir da Live 3. Sem chave, use o Plano B da seção 11.

Regras importantes:

- Cada pessoa cria a sua própria chave. Os limites de uso do plano gratuito são por projeto do Google, então chaves compartilhadas esgotam o limite de todo mundo.
- Nunca compartilhe a sua chave (chat, e-mail, captura de tela, gravação de tela).
- Nunca coloque a chave no Git. Ela vai somente no arquivo `.env`, que o `.gitignore` já exclui. Não escreva a chave no `.env.example`, porque esse arquivo é versionado.

Passo a passo:

1. Acesse o Google AI Studio em <https://aistudio.google.com/apikey> e entre com uma conta Google.
2. Crie uma chave de API com a opção "Create API key" (o nome do botão pode mudar). Se o site pedir um projeto, crie um novo ou escolha um existente.
3. Copie a chave.
4. Abra o arquivo `.env` na raiz do repositório e preencha:
   ```
   LLM_PROVIDER=gemini
   API_KEY=cole-sua-chave-aqui
   MODEL=nome-do-modelo-gemini
   ```
   O `MODEL` não tem valor padrão: informe um modelo do Gemini disponível para a sua chave (veja a lista no Google AI Studio).
5. Reinicie a API com `make run`.
6. Se a chave ou o modelo estiverem vazios (ou só com espaços) com `LLM_PROVIDER=gemini`, a API não inicia e a mensagem de erro cita `API_KEY` ou `MODEL`. A mensagem nunca mostra o valor da chave.

Se o seu `.env` é antigo e usa `GEMINI_API_KEY` e `GEMINI_MODEL`, renomeie as duas variáveis para `API_KEY` e `MODEL`. Os nomes antigos são ignorados.

### 13.1 Aviso de privacidade

O texto que você envia em `POST /summaries` vai para o Google. No plano gratuito do Gemini, o Google pode usar o conteúdo enviado para melhorar os produtos dele. Por isso, envie apenas os Sample_Texts do diretório `samples/`. Nunca envie dados pessoais, dados de clientes ou dados da sua empresa.

Os termos do plano gratuito estão na página de preços: <https://ai.google.dev/gemini-api/docs/pricing>.

A própria API também protege os seus dados: os logs trazem só metadados da chamada (provider, modelo, latência, tokens, categoria de erro e contagem de palavras) e nunca o texto de entrada, o prompt ou o resumo. A chave é enviada no cabeçalho `x-goog-api-key`, nunca na URL, e aparece mascarada em qualquer `repr` ou mensagem de erro.

### 13.2 Limites de uso

Os limites do plano gratuito do Gemini mudam com frequência. Confira os valores atuais na página oficial antes da aula: <https://ai.google.dev/gemini-api/docs/rate-limits>.

Se você atingir o limite, a API responde 429 com `error_code` igual a `rate_limit` (seção 12.4). Espere alguns segundos e tente de novo, ou use o Plano B (`LLM_PROVIDER=fake`).

### 13.3 Usar o provider Flow

O `FlowProvider` chama a API de chat do Flow (formato OpenAI/LiteLLM). Para usá-lo, preencha três variáveis no `.env`:

```
LLM_PROVIDER=flow
API_KEY=cole-seu-token-aqui
MODEL=nome-do-modelo-do-flow
```

- `API_KEY` é o token que o Flow espera no cabeçalho `Authorization: Bearer <token>`. O provider monta o cabeçalho sozinho: coloque só o token no `.env`, sem o prefixo `Bearer`.
- `MODEL` não tem valor padrão: informe um modelo disponível para o seu token no Flow.
- A URL do Flow, o tenant e o `max_tokens` são constantes de `app/providers/flow.py`, e não variáveis de ambiente.
- Reinicie a API com `make run`. Em `POST /summaries`, o campo `provider` da resposta passa a ser `"flow"`.
- Com `API_KEY` ou `MODEL` vazios, a API não inicia e a mensagem de erro cita o nome da variável, nunca o valor.

As regras de segredo são as mesmas do Gemini: o token vai só no cabeçalho `Authorization`, nunca na URL nem no corpo, e não aparece em logs, respostas de erro, `repr` nem mensagens de erro. Falhas do Flow viram os mesmos erros 429, 502 e 504 da seção 12.4. Como o texto de `POST /summaries` também vai para o Flow, envie apenas os Sample_Texts do diretório `samples/`.

## 14. Como adicionar um provider

Um provider é qualquer classe que siga a interface `LLMProvider` (um `typing.Protocol`, em `app/providers/base.py`). Para acrescentar um novo, por exemplo `MeuProvider`:

1. Crie `app/providers/meu_provider.py` com uma classe que tenha os atributos `name` e `model` (texto) e o método `async def complete(self, text: str, max_words: int) -> CompletionResult`. Ele devolve um `CompletionResult` com um `LLMOutput` e, se souber, a contagem de tokens. Quando a chamada falha, levante `LLMError` com a categoria `rate_limit`, `upstream` ou `timeout`, para que a API responda 429, 502 ou 504.
2. Registre o provider no mapa `_BUILDERS` de `app/providers/factory.py`, com o nome e uma função que recebe `Settings` e o cliente HTTP compartilhado e devolve a instância.
3. Inclua o nome no tipo `LLMProviderName` e os campos necessários (chave, modelo) em `Settings`, em `app/core/config.py`, e as variáveis correspondentes no `.env.example`.
4. Escreva os testes do novo provider, sem rede (o `tests/test_gemini_provider.py` e o `tests/test_flow_provider.py` mostram como simular a resposta HTTP).

Exemplo completo: o provider do Flow. Ele tem dois arquivos em `app/providers/`: `flow.py` (a classe `FlowProvider`, que faz a chamada HTTP e converte as falhas em `LLMError`) e `flow_wire.py` (o adapter de saída, com os modelos Pydantic da resposta de chat do Flow e a conversão do texto devolvido em `LLMOutput`). Esse é o padrão para um provider cuja resposta não vem no formato interno: todo o conhecimento do formato externo fica no adapter, e o resto da aplicação não sabe que o Flow existe. O `gemini.py` e o `gemini_wire.py` seguem o mesmo desenho. Para adicionar o Flow, só mudaram esses dois arquivos, a entrada `flow` no `_BUILDERS`, o valor `flow` em `LLMProviderName` e os testes.

Nenhuma rota nem o `SummaryService` muda: eles só conhecem a interface. A factory é o único lugar, fora dos próprios providers, que cita as classes concretas.

## 15. Idioma do código e do material

| O que | Idioma | Por quê |
|---|---|---|
| Nomes de arquivos, módulos, classes, funções, variáveis e testes | Inglês | É o padrão da indústria. As classes seguem a PEP 8 (`SummaryService`, `LLMOutput`, `ErrorResponse`). |
| Mensagens de log, de erro, de validação e de resposta HTTP | Inglês | O cliente da API e as ferramentas de log esperam texto estável, que não depende do idioma de quem usa. |
| Comentários e docstrings | Português do Brasil | É a língua de quem acompanha a aula, e os comentários explicam o porquê do código. |
| O prompt do LLM (`app/providers/prompts.py`) | Português do Brasil | É dado de produto: o texto resumido está em português e o prompt faz parte do comportamento da API. Por isso é o único arquivo de `app/` com texto acentuado. |
| `Makefile`, mensagens de `scripts/` e este README | Português do Brasil | É material de aula. |

Um teste automatizado (`tests/test_code_style.py`) falha se encontrar acentos em identificadores ou em textos de `app/`, com exceção de `prompts.py`. Os termos internos da seção 1.1 (por exemplo, "Summary_API", "Start_Tag" e "cuttable item") aparecem em comentários e mensagens e estão definidos lá.

## 16. Solução de problemas

| Sintoma | O que fazer |
|---|---|
| `make: command not found` | Instale o `make` (seção 4.2) ou use os comandos equivalentes (seção 4.4). |
| `ERRO: ... Python ... exige Python 3.11 ou superior` | Instale o Python 3.11 ou superior (seção 4.1) e rode `make install` de novo. |
| `ERRO: o ambiente virtual .venv não existe` | Rode `make install`. |
| `ERRO: app/main.py ainda não existe` | Você está na `step-1-start`. O arquivo é criado na Live 1. Para ver o resultado pronto, rode `make done N=1`. |
| `FALHOU:` no `make check` | Leia a linha de orientação logo abaixo e siga o que ela diz. |
| O Git ou o `make` não deixa trocar de tag | Guarde suas alterações com `git stash push -u` ou em um branch (seção 7.3). |
| `make next` ou `make prev` diz que o `HEAD` não está em uma tag | Vá a uma tag com `make start N=1` (ou `make done N=<número>`). |
| `make cut` recusa o arquivo | Só arquivos listados por `make cuttables N=<número>` podem ser trazidos. Confira o caminho e o número da Step. |
| A porta 8000 está ocupada | Use outra porta: `make run PORT=9000`. |
| A API não inicia e cita `API_KEY` ou `MODEL` | `LLM_PROVIDER=gemini` e `LLM_PROVIDER=flow` exigem `API_KEY` e `MODEL` (seção 13). Preencha os dois ou volte para `LLM_PROVIDER=fake`. Se o seu `.env` ainda usa `GEMINI_API_KEY` e `GEMINI_MODEL`, renomeie as duas variáveis para `API_KEY` e `MODEL`. |
| Resposta 429, 502 ou 504 | O provider atingiu o limite, falhou ou demorou demais (seção 12.4). Tente de novo ou use `LLM_PROVIDER=fake`. |
| As tags estão diferentes das que eu tinha | As tags foram republicadas (seção 8). Rode `git fetch --tags --force`. |
