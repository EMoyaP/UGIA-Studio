# UG.IA Studio

Local agentic and multimodal AI workstation for Windows. This repository is the standalone UG.IA Studio application; the former Nemotron Portable branding is retired.

The product includes a local web backend, the native Tauri desktop frontend, automatic Magnitude/llama routing, a bounded project agent, MCP/OpenSky integration and the Orchestrator endpoint used by Codex or another AI.

## Quick start

1. Install Python 3.10+ and a compatible llama.cpp runtime. Obtain a trusted GGUF model and verify its license and checksum.
2. Start the model server on loopback. Example (adjust offload and context to available VRAM):
   ```powershell
   llama-server.exe -m "D:\models\modelo.gguf" --host 127.0.0.1 --port 8080 -c 8192 -ngl 10 --alias local-model
   ```
3. Double-click `INICIAR-UGIA-STUDIO-WINDOWS.cmd` and open http://127.0.0.1:8765.
4. Put text files into `data/projects/` or set `NEMOTRON_PROJECTS` before launch. The legacy variable name remains supported for compatibility.

Target: Lenovo Windows, 64 GB RAM / 8 GB VRAM. Reserve up to 200 GB SSD for future full installation. Qwen4-35B-A3B UD-Q4_K_M is the default model, pending hardware validation, not bundled.

## Current MVP

### Orquestador local

Use `http://127.0.0.1:8765/api/orchestrator?project=<id>` to discover the selected workspace, model provider, agent endpoints, MCP configuration and authorization rules. The native Studio ficha also shows a live event console and provides **Copiar instrucciones** for Codex. Connection history is available at `/api/orchestrator/connections`.

- Local web chat, SQLite conversation history, Chat/Code/Work prompt modes and optional project text reading.
- Loopback-only backend, no external inference APIs or runtime telemetry in this code.
- No unrestricted terminal execution. Reviewed file edits, bounded agents and optional isolated build/test profiles are available; the default Qwen4 profile uses the same server for text and vision. Image generation, voice and video remain pending.
- Existing NEMOTRON_* environment variables retained for compatibility: NEMOTRON_PORT, NEMOTRON_LLM_PORT, NEMOTRON_MODEL, NEMOTRON_DATA, NEMOTRON_PROJECTS.
- Run tests: `python -m unittest discover -s tests -v`.

See [ROADMAP.md](ROADMAP.md) for acceptance criteria. No model weights, user history or downloaded runtimes are committed. The MVP has not been validated on the target hardware.

## Herramientas del frontal

- Archivos e imágenes, arrastrar y soltar, Ctrl+V, portapapeles, captura de ventana/pantalla y cámara mediante permisos del navegador. Se pueden quitar adjuntos antes de enviar.
- Seis adjuntos, máximo 12 MiB cada uno; texto UTF-8 y extracción básica de DOCX/PPTX/XLSX. PDF textual requiere pypdf; OCR no integrado. No conserva tablas ni maquetación.
- Las imágenes necesitan un modelo visual local con su proyector, configurado mediante UGIA_VISION_PORT y UGIA_VISION_MODEL. Si falta, se rechaza la petición; nunca se usa una API externa.
- El historial guarda el nombre de los adjuntos, no los binarios. La exportación y eliminación operan sobre conversaciones locales. Las pruebas nuevas están en tests/test_attachments.py. No se ha validado aún con modelos reales.

## Instalador Windows x64 — perfil inicial

Desde el código descargado, doble clic en `INSTALAR-UGIA-STUDIO.cmd` con Internet. Se prepara Python firmado, llama.cpp b12973 (CPU o CUDA), Qwen4-35B-A3B UD-Q4_K_M en dos fragmentos y mmproj-BF16.gguf de la misma revisión de unsloth/Qwen4-35B-A3B-GGUF. Se comprueba SHA-256 de los ZIP y pesos. No se borran modelos anteriores ni datos. Se recomiendan 64 GB RAM, 8 GB VRAM y 50 GiB libres para este perfil inicial; 200 GB para el objetivo completo. Se verifica espacio antes de cada descarga.

Para iniciar sin red, doble clic en `INICIAR-UGIA-STUDIO-WINDOWS.cmd`. Se inicia un único servidor de conversación y visión (alias qwen4-local, puerto 8080), contexto de 32768 con 60 GiB RAM o más, 8192 en otros equipos compatibles, capas GPU conservadoras y Flash Attention automático; pulsa Intro en la consola para cerrar. El instalador conserva modelos y datos en la carpeta elegida. No borra datos al desinstalar. No se incluyen modelos en Git.

Para compilar el instalador gráfico `UGIA-Studio-Setup.exe`, abrir `installer/UGIA-Studio.iss` con Inno Setup 6.4+ en Windows y compilar. GitHub Actions compila un EXE sin firma como artefacto cuando supera CI; no equivale a probar una instalación con modelos reales. El perfil instala el código de los agentes, no ComfyUI/FLUX, vídeo ni voz. El objetivo completo sigue en ROADMAP.md.

## Edición asistida

Selecciona un archivo del proyecto y describe el cambio, o deja la selección vacía para proponer uno nuevo. Pulsa **Preparar cambio de archivo**. El modelo propone un único archivo UTF-8 de hasta 64 KiB. La interfaz muestra el diff y el contenido final. Solo **Aplicar cambio** escribe el archivo; el token es de un solo uso, expira a los diez minutos y se invalida si el archivo ha cambiado. Se bloquean rutas externas, ocultas, enlaces y extensiones no admitidas. No se ejecuta código en esta herramienta de edición; no uses proyectos que otras aplicaciones estén modificando concurrentemente. Las herramientas agénticas, MCP y compilación aislada se describen en sus propias secciones.

## Migración Qwen4 (0.3.0)

Qwen4 sustituye los perfiles Nanbeige, Clover y Qwen3-VL. Para actualizar, conserva data/ y models/, actualiza el código y ejecuta el instalador de nuevo. El esquema anterior de configuración requiere migración. Si falta memoria, prueba `powershell -NoProfile -ExecutionPolicy Bypass -File .\installer\launch.ps1 -Context 8192 -GpuLayers 0`. El contexto de 1M y MTP no se habilitan por defecto. No se ha verificado todavía la inferencia en el Lenovo. La compilación de Setup y las pruebas de código no validan por sí solas el modelo. Fuentes: https://huggingface.co/unsloth/Qwen4-35B-A3B-GGUF y https://github.com/ggml-org/llama.cpp/releases/tag/b12973.

## Claude Code compatibility · 0.4.0

The QA / Claude Code panel reads project skills, general rules and CLAUDE.md. A restricted, manually approved MCP stdio client discovers and calls tools. See [QA-COMPATIBILITY.md](QA-COMPATIBILITY.md) for limitations and setup. No automatic hooks, agents or remote HTTP/OAuth.

## Memory Engine · 0.5.0

The Windows launcher enables native llama.cpp prompt reuse and bounded SSD snapshots for plain text Chat. Optional Q8 KV cache. No direct MFlashKV port, additional models or packages. See [MEMORY-ENGINE.md](MEMORY-ENGINE.md) for privacy, configuration, limits, and hardware validation.

## Expert Engine · 0.6.0

The Windows launcher now selects a native MoE expert cache on compatible NVIDIA/CUDA systems, using CPU-resident experts, a bounded GPU cache and mmap/lazy reads of supported tensors. Auto uses measured free VRAM, with fallback to Stable on hybrid startup failure. See [MOE-ENGINE.md](MOE-ENGINE.md) for profiles, test procedure and limitations. No new model downloads or licenses. Actual performance remains unvalidated on the Lenovo.

## Agent Engine · 0.7.0

Controlled multi-step local agent with plan, bounded project search/read, syntax checks, reviewed edits and exact-fragment patches and manually approved MCP discovery/calls. Available in **Agente de proyecto** and `agent_cli.py`. Tool results feed back into the model. No general shell or OS sandbox. See [AGENT-ENGINE.md](AGENT-ENGINE.md) for limits, security and validation.

## Team Engine · 0.8.0

Read-only specialist teams share Qwen4; adaptive 1–2 inference slots, 2–5 specialists, coordinator synthesis, lightweight repo map and root AGENTS.md. See [TEAM-ENGINE.md](TEAM-ENGINE.md) and [RESEARCH-ROADMAP.md](RESEARCH-ROADMAP.md). No new dependencies. Actual hardware and model behavior require validation.

## Security & Execution / Context foundations · 0.9.0

Optional reviewed local Docker Python test execution (preinstalled pinned image, no network/host fallback), path-scoped instructions and bounded skill loading, explicit SQLite checkpoints. See [EXECUTION-CONTEXT.md](EXECUTION-CONTEXT.md). Actual Docker and Qwen4 validation pending; no arbitrary terminal or write-capable parallel agents.

## Code Intelligence & Web Knowledge · 0.10.0

New empty-project creation, 12/24/48-step budget, expanded text-language support, bounded lexical code graph with local import links, optional individually reviewed public SearXNG search and documentation reading. See [CODE-WEB-ENGINE.md](CODE-WEB-ENGINE.md). Offline by default; no universal build/SDK or arbitrary terminal. No model or Python dependency added.

## Universal Build Engine · 0.11.0

13 fixed build/test recipes across Python, Node.js, Go, Rust, Maven, .NET and CMake; stack detection, local immutable image configuration, offline dependency caches, reviewed isolated execution and actual exit/log feedback. See [BUILD-ENGINE.md](BUILD-ENGINE.md). No automatic SDK/package downloads or artifact export. Real container builds and model performance pending.

## Reviewed Experience Engine · 0.12.0

Opt-in project-scoped local lessons, optional explicitly shared generic lessons, bounded retrieval and human feedback-based ranking. See [EXPERIENCE-ENGINE.md](EXPERIENCE-ENGINE.md). No training, automatic memory extraction or permission changes.

## Maintenance audit · 0.12.1

Shared generic project path restrictions, metadata link/reparse rejection, real tokenizer preflight for agent actions, pinned PDF dependency in CI, revision-preserving repair and local diagnostics. See [AUDIT-0.12.1.md](AUDIT-0.12.1.md). Run `powershell -NoProfile -File .\installer\diagnose.ps1` (optional `-CheckHashes`). To update source only, stop Studio, back up `data/` and `studio-config.json`, replace application files from the same branch without removing `data/`, `models/`, `runtime/` or `downloads/`, and run diagnostics. No new model required. Installer repair needs Internet; only use `-RefreshModel` when intentionally changing the installed revision.

## Performance maintenance · 0.12.2

Volatile single-agent KV prefix reuse, native inference metrics and optional CPU/batch controls; bootstrap repair fix. See [PERFORMANCE.md](PERFORMANCE.md). No claimed hardware speedup until measured.

## 0.13 — integration foundations and adaptive performance

Shared incremental-parse code index, impact queries, local skill ranking, empirical team concurrency, optional verified Codebase Memory MCP config, optional local Firecrawl reader, in-run document reuse and opt-in ngram speculation. See [INTEGRATIONS-0.13.md](INTEGRATIONS-0.13.md). External integrations require operator setup and live validation; no automatic installations or cloud services.

## 0.14 — hardware calibration

Local fixed synthetic inference suite, exact output checks, profile metadata, comparable report ranking. See [CALIBRATION.md](CALIBRATION.md). No automatic configuration change or claimed measured improvement.

## 0.15 — persistent public document memory

Reviewed per-project excerpts, local SQLite, SHA-256, freshness limits and offline lexical retrieval. Optional UI library and CLI flags. See [DOCUMENT-MEMORY.md](DOCUMENT-MEMORY.md). No extra dependency or model; no automatic storage or verified speedup.

## 0.16 — Skill Intelligence

Local stack hints, skill ranking, exact text review and SHA-256 pins, optional strict single-agent mode. See [SKILL-ENGINE.md](SKILL-ENGINE.md). No automated installs or security certification. Fixed API project-route shadowing.

## 0.17 — controlled event work queue

Explicit local event intake, deduplication, persistent work states and read-only adaptive team execution via CLI. See [WORK-ENGINE.md](WORK-ENGINE.md). No webhook, automatic remote actions or write-capable worktree agent.

## 0.18 — speculative decoding experiments

Explicit text-only single-slot profiles for NgramSimple/NgramMapK and conditional MTP; bounded GGUF header preflight, baseline comparison and calibration metadata. See [SPECULATIVE.md](SPECULATIVE.md). Off by default; no real hardware speedup or MTP compatibility claim.

## 0.19 — measured strategy learning

Opt-in local feedback from completed teams, matched tasks, quality-aware empirical recommendations and deletion. See [LEARNING-ENGINE.md](LEARNING-ENGINE.md). No training or automatic changes.

## 0.20 — acceptance candidate (not 1.0)

Fixed public coding fixtures, independent local Docker oracle staging and comparable operator reports. See [ACCEPTANCE.md](ACCEPTANCE.md). Actual Qwen4/Claude Code/Codex evaluation and stable-release gates remain pending.

## 0.20.1 — container acceptance phase 1

Real Linux Docker smoke workflow for Python, Node.js and Go, positive/negative checks, shared build/test lock, Go executable temp fix. [CONTAINER-VALIDATION.md](CONTAINER-VALIDATION.md). Check Actions for actual results; real Lenovo/model acceptance pending.

## 0.20.2 — container acceptance phase 2

Node TAP reporter correction, Rust real build/test smoke fixtures, .NET 10 real build/negative compile fixtures and offline empty NuGet feed fallback. See [CONTAINER-VALIDATION.md](CONTAINER-VALIDATION.md). New CI results required. No model or training changes.


## 0.20.3 — container acceptance phase 3

0.20.2 CI verified successful for Windows and the five Docker families. Added C/C++ CMake real smoke fixtures with build, passing/failing CTest, expected compiler failure and no-tests rejection. See [CONTAINER-VALIDATION.md](CONTAINER-VALIDATION.md). New CI results required; Maven and package-based .NET tests remain pending. No new model or runtime dependency.


## 0.20.4 — container acceptance phase 4

0.20.3 six Linux Docker jobs verified successful. Adds Maven/Java JUnit and package-based .NET MSTest positive/negative smoke tests, with fixed CI-only dependency provisioning and exact local derived image IDs. Studio continues to run builds offline, with no automatic downloads. CI results pending; see [CONTAINER-VALIDATION.md](CONTAINER-VALIDATION.md).


## 0.20.5 — target Docker acceptance

All seven 0.20.4 Linux Docker families and Windows CI verified successful. New explicitly approved offline source-checkout target report for the same fixed fixtures, with blocked/failed/passed outcomes and strict full-matrix flags. See [BUILD-ENGINE.md](BUILD-ENGINE.md). No actual Lenovo/Windows Docker validation yet, no new model or automatic downloads.


## 0.21.0 — Worktree foundation

Operator-only CLI creates detached Git worktrees at an exact base, inspects isolated tracked changes and refuses unsafe cleanup. See [WORKTREE-ENGINE.md](WORKTREE-ENGINE.md). No agent write integration, automatic merge or new model; actual CI pending.


## 0.21.1 — isolated writing teams

0.21.0 Windows CI verified successful. Explicit operator task/file assignments, independent detached worktrees, per-edit approval, shared adaptive inference slots, same-path conflict review, CLI/API. No automatic merge, test execution in writer mode or persistent agent resume. See [WORKTREE-ENGINE.md](WORKTREE-ENGINE.md). New CI and Qwen4 validation pending.


## 0.21.2 — reviewed integration candidates

0.21.1 Windows CI verified successful. New CLI previews and hashes disjoint reviewed writer changes, stages a separate detached integration candidate, and offers explicitly approved fixed offline build/test validation. Original source unchanged; no automatic merge, publishing or exact recovery. See [WORKTREE-ENGINE.md](WORKTREE-ENGINE.md). New CI pending.


## 0.21.3 — writer recovery

0.21.2 Windows CI verified successful. Opt-in SQLite stable-boundary writer checkpoints, explicit recovery with content checks, invalidated approvals, interrupted-operation blocking and separate checkpoint deletion. Not exact inference-context resume; no automatic recovery of ambiguous edits. See [WORKTREE-ENGINE.md](WORKTREE-ENGINE.md). CI pending.


## 0.22.0 — direct local workspaces

Native Windows folder selection and session-authorized external project IDs, direct agent editing without Git, scoped file attachments and edit review. See [WORKSPACE.md](WORKSPACE.md). No unrestricted host shell or persistent recents yet. CI pending.


## 0.22.1 — recent folders and scoped chat

Optional local recent folders with native reauthorization, stable path-based project IDs, separate chat histories, legacy history migration and objective checkpoints. Corrects 0.22.0 temporary-root test fixture. See [WORKSPACE.md](WORKSPACE.md). CI pending.


## 0.22.2 — local explorer and Codex reference

0.22.1 Windows CI verified successful. New bounded read-only explorer, literal path search and line-numbered preview. Select files for existing chat/reviewed edits. See WORKSPACE.md and CODEX-REFERENCE.md. No imported upstream binaries or dependencies. New CI pending.


## 0.22.3 — integrated manual code editor

0.22.2 Windows CI passed. Edit and create UTF-8 files from explorer, explicit diff review, stale-file checks at proposal and approval, hardlink rejection. No model needed. See WORKSPACE.md. CI pending.


## 0.22.4 — Codex sandbox acceptance
0.22.3 Windows/Docker CI passed. Operator-only probe uses independently provisioned native Codex sandbox. No custom sandbox, no bundled binary, no arbitrary host execution. See CODEX-SANDBOX.md. CI pending.


## 0.22.5 — native Responses API contract
0.22.4 Windows CI passed. Use llama.cpp native Responses API, no duplicate translation layer. Fixed authenticated local probe covers text, SSE, synthetic tool calls and replay; see CODEX-RESPONSES.md. CI and real Qwen4 acceptance pending.


## 0.22.6 — native Codex App Server experiment
0.22.5 Windows CI passed. Operator-only source-checkout probe for upstream App Server initialization, verified local provider, ephemeral thread and optional fixed text turn. No production terminal or agent switch. See CODEX-APPSERVER.md. New CI pending.


## 0.22.7 — native Codex executable CI
0.22.6 Windows CI passed. New separate Linux container workflow uses pinned official Codex 0.169.0 executable and fixed synthetic loopback Responses fixture. Actual native CI pending; no Qwen4/Windows proof, no bundled Codex. See CODEX-NATIVE-CI.md.


## 0.22.8 — native Codex filesystem/process fixture
0.22.7 native executable Linux interoperability CI passed. 0.22.8 adds fixed upstream file operations and buffered/streamed process checks to separate isolated CI, not a production terminal. See CODEX-NATIVE-CI.md. New CI pending.


## 0.22.9 — model identity and UI foundation
0.22.8 Windows and native Codex CI passed. Explicit configured model identity across core inference, benchmark and native probe; no silent first-model fallback. Initial navy/turquoise frontend cleanup, collapsible advanced settings, theme and text-size preferences. See MODEL-ARCHITECTURE.md and UI-DESIGN.md. Managed launcher still Qwen4 baseline; live switching and provider adapters pending. New CI pending.


## 0.23.0 — Windows parity and native process lifecycle
0.22.9 Windows and native Linux CI passed. Windows is primary platform; no feature-reduced stable edition. New fixed native Codex lifecycle tests in Linux and Windows hosted CI, with distinct policies. No production terminal or unsandboxed agent action. See WINDOWS-PARITY.md. CI pending.


## 0.23.1 — Windows lifecycle cleanup correction
0.23.0 installer CI and Linux native lifecycle passed; Windows native fixture failed on a locked background plugin clone during cleanup. Disable plugin sync for fixed probes and preserve failure evidence with bounded cleanup retries. Windows rerun pending; no product feature removal. See WINDOWS-PARITY.md.


## 0.23.2 — native interactive terminal acceptance
0.23.1 native Windows/Linux lifecycle CI passed. Add fixed native PTY input, resize, Ctrl+C signal handler and post-PTY session reuse tests on both platforms. No production terminal yet; new CI pending. See WINDOWS-PARITY.md.


## 0.23.3 — native descendant process acceptance
0.23.2 native Windows/Linux PTY CI passed. New fixed three-generation process fixtures verify explicit termination and timeout against OS process state, distinguishing inactive zombies from reaped processes. New CI pending; no production terminal yet. See WINDOWS-PARITY.md.


## 0.23.4 — Windows process-tree fixture portability
0.23.3 native Linux CI passed; Windows earlier PTY/single-process checks passed, process-tree test failed before readiness. Fix binary marker and CRLF parsing, add diagnostics and three regression tests. No production terminal yet; new CI pending. See WINDOWS-PARITY.md.


0.23.4 native Windows/Linux CI 48242995689 and installer 48242995719 passed. Windows descendant fixtures observed all three processes gone after terminate and timeout. 0.23.5 adds an actual manual terminal panel with native-confirmed external PowerShell/CMD window rooted in authorized workspace, fixed argv and filtered environment; no arbitrary HTTP shell input, no agent access and no claim of embedded terminal or sandbox. Eight mocked unit tests. New CI and interactive Windows acceptance pending. See MANUAL-TERMINAL.md.


0.23.6 — 0.23.5 Windows CI 48244750743 passed. Implement actual read-only integrated execution output in collapsible terminal panel: only last approved single-agent isolated build/test result, bounded 16384 chars, output controls stripped, workspace-scoped browser display, no output persistence or new model tools, no raw command input. This is final buffered output, not live streaming or an interactive embedded shell. Preserve native manual PowerShell/CMD. Reuse xterm.js 5.5.0 MIT distribution (reference baseline, not latest), pin npm tarball SHA-512 from public package-lock evidence, download/verify/extract only exact JS/CSS/license at build time, bundle via existing static installer glob; no install scripts, CDN, runtime download or Node dependency for users. Source checkout without assets falls back to plain text. CI verifies asset provisioning and compilation; actual browser/desktop interaction still pending. Six new unit tests. Future interactive embedded terminal needs dedicated desktop authorization/transport, connection loss and cleanup acceptance; never expose unrestricted HTTP shell input or remove agent isolation.


0.23.7 — 0.23.6 Windows installer CI 48245539132 and all seven Linux container family jobs 48245539124 passed, including verified offline xterm assets. Add source-checkout-only single-owner incremental native PTY client adapter codex_pty_channel.py reusing the existing upstream RPC correlation and output bounds. Ordered base64 frames (max 4096 bytes per stream), no duplicate bytes, bounded polling, input/resize validation, final exit only after all buffered bytes consumed, explicit idempotent native close. Real fixed interactive fixture requires readiness output before input, two sequential input/output rounds, child-observed resize, exact byte reconstruction and connection reuse. Additional explicit PTY close fixture; four simulated regression tests. No browser route or arbitrary shell launch, no new production permissions/dependencies, no model inference, no packaging of this CI adapter as a production service. Linux externally isolated; Windows trusted fixed unsandboxed fixture. Actual CI pending. Still need dedicated native operator session authorization and transport, browser renderer input/byte integration, disconnect and process-tree cleanup acceptance before interactive embedded terminal on real projects. Existing panel remains read-only build/test output and external native consoles.


0.23.8 — 0.23.7 native Windows/Linux CI 48246469618 and installer 48246469568 passed. New final native acceptance stage starts a fixed three-generation PTY tree, independently observes three active PIDs, closes the client stdin pipe (EOF) without terminate RPC, and checks that all three become inactive within five seconds, before the 15-second native timeout and before fallback transport cleanup. Verify startup within five seconds; report inactive zombies separately from reaped/missing PIDs. Do not mask failures with the existing Stdio.close fallback; this remains a fixed disposable CI fixture only, not a guarantee of abrupt host kill, detached descendants, browser disconnect, or sandbox enforcement. Four additional regression tests cover EOF observation, surviving descendant, initial activity and strict PTY marker parsing. New actual CI pending. No new browser endpoint, agent privilege, production terminal, model or hardware dependency. Next: dedicated local operator authorization, lease/session lifecycle and separately authenticated renderer transport; actual target desktop tests remain required.


0.23.9 — 0.23.8 actual native Windows/Linux CI 48251435990 passed. Windows PTY EOF test observed all three fixed PIDs gone in 0.026 s without terminate RPC or fallback cleanup; fixture timing is not a general performance guarantee. Installer run 48251435975 was still running when inspected. Add reusable in-process TerminalSession lease, source-checkout acceptance only: trusted caller resolves workspace, requests explicit confirmation before channel creation, revalidates workspace, issues random 256-bit capability bound to workspace, enforces single RPC owner, monotonic idle/absolute expiry, explicit authenticated heartbeat (polls do not renew), and revokes before native close. No raw RPC dispatch or browser route. Cleanup failure is explicit; owner must invoke expiry periodically and clean transport on error. Test synthetic approval only, actual native dialog integration pending. Nine unit tests; native fixed PTY tree lease-expiry check verifies all three PIDs inactive, cross-workspace request and expired credential denied, and connection reuse. Real CI pending. No production authorization claim, no automatic watchdog yet, no general command execution or native agent sandbox validation. Next wire a dedicated operator-only local session owner and renderer transport, with actual desktop authorization, independent watchdog and browser disconnect tests. No new runtime dependencies or hardware changes.


0.24.0 — 0.23.9 native Windows/Linux CI 48251812685 and installer 48251812697 succeeded. Add source-checkout-only TerminalSupervisor: dedicated single-owner worker, bounded 16-item typed request queue, independent monotonic session-expiry checks even without client traffic, credential handoff only to trusted caller, explicit shutdown/join and cleanup-failure reporting. Inflight ambiguous timeout stops session rather than replaying terminal input; queued cancelled requests are skipped. Six unit tests. Native fixed three-generation PTY test leaves client completely idle and independently verifies automatic expiry, all three PIDs inactive, stale input denied and connection reuse. Actual CI pending. No new HTTP route, no arbitrary command execution, no real native desktop authorization or browser connection yet. The worker is cooperative, not a hard watchdog against blocked native RPCs; the trusted transport owner must still handle failed cleanup. Existing 16 KiB fixture output cap, fixed process runtime and CI transport remain. Next: renderer bridge with dedicated desktop authorization, production transport limits and actual desktop acceptance; model catalog and code/preview panels remain scheduled. No extra inference model or hardware dependency.


0.24.1 — 0.24.0 native CI 48287397489 and Windows installer CI 48287397287 passed. Prioritize Codex-style workspace layout: real nonmodal right-hand file dock alongside the existing project/thread navigation and central chat; reuse the current explorer listing/search/preview and reviewed manual editor (no replacement engine or new API). Existing logo and light/dark palette retained, collapsible desktop navigation with local preference, workspace/thread header and active-thread indicator, responsive overlay on narrower screens. File selection stays visible alongside chat on desktop; mobile attachment returns to composer. Workspace switching invalidates stale explorer requests and reloads the authorized project. Manual edit and diff approval remain modal and digest-checked; terminal remains existing read-only result panel and external manual consoles. New CI pending; no browser screenshots or interactive desktop acceptance claimed. Next: independently authorized xterm/Codex production bridge remains a release gate; visible model catalog and safe runtime reload, integrated editor/diff and application preview remain scheduled. No new runtime dependencies or hardware requirements.


0.24.2 — Add a real read-only local model catalog accessible from the workspace header (Codex-style model affordance, not a model switch). Reuse the existing explicit startup alias and authenticated loopback client. GET /api/models/catalog reports advertised, missing configured alias, empty, unreachable, malformed, or oversized catalog; no arbitrary endpoints, no raw provider metadata, no fallback to another alias. Status discovery uses a 5-second socket-operation timeout and 256 KiB response bound, at most 256 rows. These are not a strict end-to-end wall-clock guarantee. UI marks the startup-selected alias and explicitly distinguishes advertisement from weight installation, loading and tested inference. Refresh does not change model, initiate inference, download weights or modify cache. Five new model-policy unit tests; installer version updated. 0.24.1 CI 48356604862 was still running when inspected. New CI and interactive Lenovo/browser acceptance pending. Safe runtime reload and dedicated authorized interactive terminal remain separate gates. No new runtime dependencies or hardware requirements.


0.24.3 — 0.24.2 native CI 48357115640 and Windows installer CI 48357115808 succeeded. Reorder immediate roadmap to support first Lenovo text-model acceptance while its vision projector downloads. Add operator-triggered 'Probar modelo de texto' to existing catalog, reusing fixed calibration_engine copy case (exact JSON response), model identity, local API and inference lock; no arbitrary prompt, model choice, files, download, external provider or vision requirement. Strict same-origin + consent, launcher authentication, refuse active cached agent owner, check reported slots idle before token budget and again before clearing temporary slot; shared Studio inference lock, not exclusive against external local clients. Native timings only when returned, no invented values; show exact response pass/fail, request elapsed, reported generation/prompt throughput, token counts and context. This is one synthetic structured-text test, not a coding/vision benchmark or proof of loaded weight identity. No permanent performance result or automatic settings changes; temporary slot cache erased before and after the test, persistent cache files and chats retained. Four new regression tests. UI uses existing catalog modal, no new runtime dependencies. CI and real Lenovo acceptance pending. Interactive embedded terminal bridge remains next planned release gate; not replaced by calibration UI.


0.24.4/0.24.5 — Lenovo blocking bug: single agent returned ValueError and no plan. Strict action parsing with one repair attempt, bounded local diagnostics (raw output may include private data), plan schema, shorter first prompt, template thinking disabled when supported, per-call native timings. 0.24.5 exposes running/cancelling, releases agent state lock during inference, uses a fixed-loopback socket with cancellation and shared 300s per-step deadline including repairs, polls status in the UI, discards late actions after cancellation. Checks reported slot idle before inference and after disconnect; warns if cleanup not confirmed. No claim that disconnect immediately stops native generation, and external clients or other routes still require care; stop during approved non-inference tool execution remains cooperative. Existing explicit write approval retained. Scripted disk regression plus concurrent cancellation test; real Lenovo Qwen4 and browser acceptance still required. CI pending. No changes to model weights. References: pinned Codex turn status/interrupt and tool router, llama.cpp b12973 server README schema and chat_template_kwargs.


Experimental engine compatibility: see [ENGINE-COMPARISON.md](ENGINE-COMPARISON.md) and `engine_compare.py` for supervised llama.cpp, PolyStrata and Extensa evaluation. No new runtime or model is automatically installed; production integration is pending.

Agent software workflow: the local agent is instructed to create real project files in the selected workspace, tailor the design instead of returning snippets or a generic template, and report only observed build/run results. Direct commands and npm package execution require a fresh human approval that displays the arguments and workspace; output is bounded and shown in the agent record. For web UI work, Modern Web Guidance search/retrieve uses the same approval path. Its anonymous telemetry is disabled by the runner, while npm package retrieval remains visible and must be approved. Commands run as the signed-in user and are not isolated by an OS sandbox. Interactive PC testing is conditional on a configured local MCP desktop/browser bridge; the agent does not yet ship its own Windows UI automation driver. Without such a bridge it can run approved builds and browser tests, but must mark native app interaction as unavailable.
