<!--
    SPDX-FileCopyrightText: 2026 Tiago D. Nina
    SPDX-License-Identifier: CC0-1.0
-->

# Plano: Integração MCP (controle do Kdenlive por assistentes de IA)

> **Objetivo:** permitir que um assistente de IA (ex.: Claude) controle uma
> instância do Kdenlive em execução — abrir/editar projetos, inserir clips,
> criar títulos (com formatação como negrito), consultar o estado da timeline e
> renderizar — através de um **servidor MCP** (Model Context Protocol) que
> conversa com o Kdenlive via **D-Bus**.

Este documento é o mapa de implementação. Nada aqui altera o fluxo de trabalho
oficial do projeto (KDE Invent); é um recurso novo e opcional.

---

## 1. Descoberta-chave (por que isso é viável com pouco risco)

O Kdenlive **já expõe métodos chamáveis por D-Bus**. Não vamos inventar
infraestrutura — vamos estender um padrão que já está no código:

| Fato no código | Referência |
| --- | --- |
| `KDBusService` registra a app no barramento de sessão | `src/main.cpp:528` |
| Métodos já marcados `Q_SCRIPTABLE` e chamáveis por D-Bus | `src/mainwindow.h:373-374` (`addProjectClip`, `addTimelineClip`) |
| Interface D-Bus gerada por CMake | `src/CMakeLists.txt:99` (`qt_add_dbus_adaptor`) |
| Interface XML de rendering existente | `src/org.kdenlive.MainWindow.xml` (`org.kde.kdenlive.rendering`) |
| ~182 ações nomeadas, disparáveis por nome | `src/mainwindow.cpp` (`actionCollection()->action("...")->trigger()`) |
| Formatação de texto (negrito/fonte/cor) do Titler | `src/titler/titledocument.cpp`, `titlewidget.cpp` |
| Nome do serviço no barramento | `org.kde.kdenlive-<PID>` (`src/render/renderserver.cpp:19`) |

Conclusão: dá para adicionar métodos `Q_SCRIPTABLE` novos ao Kdenlive e chamá-los
de um processo externo (o servidor MCP) sem tocar na arquitetura.

---

## 2. Arquitetura

```
┌─────────┐   MCP over stdio   ┌────────────────────┐   D-Bus (session bus)   ┌──────────────────┐
│ Claude  │ ─────────────────▶ │ Servidor MCP       │ ──────────────────────▶ │ Kdenlive rodando │
│ (host)  │ ◀───────────────── │ (Python)           │ ◀────────────────────── │ (GUI ou headless)│
└─────────┘   tools/resources  └────────────────────┘   métodos Q_SCRIPTABLE   └──────────────────┘
                                        │
                                        └── (opcional) edição/geração de .kdenlive XML + render via `melt`
```

- **Servidor MCP (Python):** processo separado. Expõe *ferramentas* MCP ao
  Claude e as traduz em chamadas D-Bus. Não precisa ser compilado junto do
  Kdenlive; itera rápido.
- **Camada de scripting D-Bus no Kdenlive (C++):** métodos novos `Q_SCRIPTABLE`
  ligados ao `Core`/`MainWindow`. É a única parte que exige recompilar.

### Dois níveis de controle (o "A" e o "B" que discutimos)

- **Nível A — disparar ações (comandos sem parâmetro):** um método
  `triggerAction(nome)` destrava as ~182 ações da UI. Simples, mas age sobre "o
  que estiver selecionado" e não retorna dados.
- **Nível B — métodos ricos (parametrizados, com retorno):** métodos dedicados
  como `insertClip(...)`, `addTitle(...)`, `timelineState()`, `renderTo(...)`.
  É onde mora o controle real. Ambos convivem no mesmo adaptor.

---

## 3. Componentes a construir

### C1. Interface D-Bus de scripting (Kdenlive, C++)
Nova interface `org.kde.kdenlive.scripting`, exposta em um objeto próprio no
caminho `/kdenlive/scripting`. Duas opções de implementação, mesmo resultado:

- **(preferida) Métodos `Q_SCRIPTABLE`** numa classe adaptadora dedicada
  (`ScriptingInterface : public QObject`), registrada com
  `QDBusConnection::sessionBus().registerObject(...)`. Mantém o `MainWindow`
  limpo e concentra a superfície de automação num só lugar.
- **(alternativa)** Adicionar métodos `Q_SCRIPTABLE` direto no `MainWindow`,
  como os já existentes `addProjectClip`/`addTimelineClip`.

### C2. Ligação com o `Core` (Kdenlive, C++)
Cada método D-Bus chama a API interna existente. Exemplos de âncoras já
mapeadas em `src/core.h`:

- estado do projeto → `projectDuration()`, `getMonitorPosition()`
- seleção → `selectBinClip(id)`, `selectTimelineItem(id)`
- modelo de itens → `projectItemModel()`
- inserção de clips → via `MainWindow::addTimelineClip` / modelo da timeline
- títulos → reusar o pipeline do Titler (`titledocument`) para gerar o clip

### C3. Servidor MCP (Python)
- SDK oficial de MCP para Python (`mcp`), transporte **stdio**.
- Cliente D-Bus via `dbus-python` ou `jeepney` (sem dependências pesadas).
- Descobre o serviço `org.kde.kdenlive-<PID>` automaticamente.
- Expõe *tools* (comandos) e *resources* (estado do projeto, só leitura).

---

## 4. Ferramentas MCP iniciais (mapa tool → método D-Bus)

| Ferramenta MCP | Nível | Método D-Bus | Reusa (Kdenlive) |
| --- | --- | --- | --- |
| `kdenlive_status` | B | `timelineState() -> json` | `projectDuration`, modelo da timeline |
| `open_project(path)` | B | `openProject(path)` | fluxo de abertura de projeto |
| `add_clip_to_bin(url)` | B | já existe: `addProjectClip(url)` | `mainwindow.cpp:2654` |
| `insert_clip_on_timeline(url)` | B | já existe: `addTimelineClip(url)` | `mainwindow.cpp:2666` |
| `insert_clip_at(url, track, frame)` | B | `insertClip(url, track, frame)` | modelo da timeline |
| `add_title(text, {bold,font,color,pos})` | B | `addTitle(text, propsJson)` | Titler |
| `render_to(path, preset)` | B | `renderTo(path, preset)` | pipeline de render / CLI |
| `run_command(name)` | A | `triggerAction(name)` | `actionCollection()->action()` |
| `list_commands()` | A | `availableActions() -> [nomes]` | `actionCollection()` |

*Começamos com um subconjunto pequeno (ver Fase M2) e ampliamos.*

---

## 5. Fases e marcos (cada um testável de forma isolada)

### M0 — Andaime (sem recompilar o Kdenlive)
- Servidor MCP Python mínimo que se conecta ao Kdenlive já em execução e chama
  os métodos **existentes** `addProjectClip` / `addTimelineClip`.
- Ferramentas MCP: `add_clip_to_bin`, `insert_clip_on_timeline`.
- **Entrega:** prova de que Claude → MCP → D-Bus → Kdenlive funciona ponta a
  ponta, usando só o que já existe. Valida o ambiente antes de escrever C++.

### M1 — Nível A (disparar ações)
- Adaptor C++ `ScriptingInterface` com `triggerAction(name)` e
  `availableActions()`.
- Ferramentas MCP: `run_command`, `list_commands`.
- **Entrega:** as ~182 ações da UI ficam acessíveis ao Claude.

### M2 — Nível B básico (o "poder de verdade")
- Métodos ricos: `timelineState()`, `insertClip(url, track, frame)`,
  `addTitle(text, props)`.
- Ferramentas MCP correspondentes, incluindo **título com negrito**.
- **Entrega:** Claude lê o estado e faz edições parametrizadas.

### M3 — Render e projeto
- `openProject(path)`, `saveProject()`, `renderTo(path, preset)`.
- **Entrega:** ciclo completo abrir → editar → renderizar por IA.

### M4 — Robustez e DX
- Tratamento de erro/retorno estruturado (JSON), timeouts, autodescoberta do
  PID, documentação de uso, exemplo de configuração do MCP no host.
- (Opcional) modo headless para automação em lote via `.kdenlive` XML + `melt`.

---

## 6. Estrutura de arquivos proposta

```
src/scripting/                      # novo módulo C++ (nível A + B)
  scriptinginterface.h
  scriptinginterface.cpp
  org.kde.kdenlive.scripting.xml    # descrição da interface D-Bus
  CMakeLists.txt                    # qt_add_dbus_adaptor(...)

tools/mcp-server/                   # servidor MCP (Python), fora do build C++
  pyproject.toml
  kdenlive_mcp/
    __init__.py
    server.py                       # define as tools/resources MCP
    dbus_client.py                  # wrapper D-Bus (jeepney)
  README.md                         # como configurar no host MCP

dev-docs/mcp-integration-plan.md    # este documento
```

Integração no build: adicionar `add_subdirectory(scripting)` no `src/CMakeLists.txt`,
protegido por uma opção CMake `BUILD_SCRIPTING` (default OFF) para não afetar
builds padrão. Requer `USE_DBUS=ON` (já é o default em Linux/BSD).

---

## 7. Build e teste local

```bash
# Kdenlive com a interface de scripting habilitada
cmake -B build -DBUILD_SCRIPTING=ON -DUSE_DBUS=ON
cmake --build build -j$(nproc)

# Rodar o Kdenlive
./build/bin/kdenlive &

# Inspecionar a interface D-Bus (confere que os métodos aparecem)
qdbus org.kde.kdenlive-$(pgrep -n kdenlive) /kdenlive/scripting

# Chamar um método manualmente (smoke test, sem MCP)
qdbus org.kde.kdenlive-$(pgrep -n kdenlive) /kdenlive/scripting \
  org.kde.kdenlive.scripting.triggerAction add_subtitle

# Servidor MCP
cd tools/mcp-server && pip install -e . && python -m kdenlive_mcp.server
```

---

## 8. Decisões em aberto (a confirmar antes/durante a implementação)

1. **Adaptor dedicado vs métodos no MainWindow** — recomendo o adaptor dedicado
   (`/kdenlive/scripting`) por organização e segurança.
2. **Segurança** — o barramento de sessão é local ao usuário. Ainda assim, expor
   "poder total" merece: (a) opção CMake para desligar tudo, e talvez
   (b) uma flag de runtime `--enable-scripting`. A definir.
3. **Biblioteca D-Bus no Python** — `jeepney` (puro Python, sem libs de sistema)
   vs `dbus-python` (mais comum, precisa de build). Recomendo `jeepney`.
4. **Retornos estruturados** — padronizar em JSON (string) nos métodos D-Bus
   para evitar tipos D-Bus complexos.
5. **Upstream?** — se a intenção for propor ao Kdenlive oficial, o caminho é
   KDE Invent (GitLab). Para experimentação, o fork basta.

---

## 9. Não-objetivos (desta fase)

- Não substituir a UI nem criar automação visual/gravação de macros.
- Não expor a interface pela rede (apenas barramento de sessão local).
- Não cobrir todas as 182 ações com métodos ricos — o Nível A já as alcança;
  promovemos a métodos ricos apenas as mais usadas, sob demanda.
