# Plan de evolución y aceptación

Hardware objetivo: Windows Lenovo, 64 GB RAM, 8 GB VRAM. GPU y CPU exactas sin confirmar. SSD: reservar 200 GB; estimación sujeta a tamaños y dependencias definitivos.

1. Mantener UG.IA Studio como producto independiente. Integrar React/TypeScript/Tauri y FastAPI cuando aporte valor; autenticación local, cancelación, streaming, gestión de contexto y orquestación mediante API/MCP.
2. Agentes: plan, herramientas con esquemas estrictos, permisos por acción, vista previa de diffs, aprobación para escritura/terminal, límites de tiempo y pasos, registro, sandbox real. MCP local con allowlist, sin acceso general a secretos.
3. Inferencia: Qwen4-35B-A3B UD-Q4_K_M para texto y visión; validar GGUF, licencia y compatibilidad real. Comparar éxito, tiempo hasta primer token, tokens/s, RAM/VRAM, llamadas correctas con igual cuantización/contexto. No inferir equivalencia con Codex a partir de benchmarks ajenos. Cargar un modelo GPU a la vez. Comenzar con 32K en 64 GB RAM; bajar a 8K si hay presión de memoria.
4. Studio: ComfyUI local, workflow validado FLUX.2 Klein 4B cuantizado. Aceptación: generar y editar imagen local, devolver archivo y liberar GPU antes de reactivar LLM. Wan opcional, solo si viabilidad medida.
5. Visión integrada Qwen4, voz Faster-Whisper/Piper y memoria SQLite + índice vectorial local. Consentimiento para guardar memoria; exportar/eliminar datos y evitar embeddings externos.
6. Instalador Windows, dependencias fijadas, catálogo local con hashes/licencias, diagnóstico, sin telemetría, prueba con red desconectada, pruebas de seguridad y recuperación de sesión.

No declarar módulos completados hasta superar sus pruebas. Validar en Windows antes de publicar una versión estable.

Phase 0.4: project inventory, selected skill context and manually approved MCP stdio implemented. Remaining: scoped rules, autonomous tool loops, remote MCP/OAuth, real QA validation, sandbox.

Phase 0.7: first-party bounded runtime, web/CLI, plan, bounded repository reads/search, Python/JSON syntax checks, approved file replacement/unique-fragment patches and stdio MCP feedback. Next: persistent runs, scoped rules, isolated terminal/test runner, context tokenizer, multi-agent orchestration, real model evaluations. OpenCode/Codex integration remains an alternative to validate, not bundled.

Phase 0.8: bounded read-only teams and coordinator, one shared model, adaptive 1–2 inference permits based on available RAM/configured slots and failures; single-slot fallback, tokenizer preflight, Python repo map, root AGENTS.md. Remaining improvements and research: [RESEARCH-ROADMAP.md](RESEARCH-ROADMAP.md). No sandboxed shell or persistent agent state yet.

Phase 0.9: optional isolated Python unittest runner, approvals and manifest binding, simple scoped instructions and dynamic skill loading, explicit restart checkpoints. Next: real isolation validation, richer context/LSP, worktree conflict handling, exact resume, remote MCP/OAuth opt-in and representative benchmarks before 1.0. No claim of completed roadmap.

Evaluation foundation: record model-reported token counts, round time and sequential/adaptive comparison driver; manual acceptance and real performance measurements remain pending.

Phase 0.10: bounded code intelligence (Python AST and multilang heuristics, lexical retrieval + local imports), empty-project creation, expanded file allowlist, adjustable step budget, optional reviewed web search/documentation via SearXNG. Tree-sitter/LSP, real multi-stack execution profiles, exact session resume, write-capable agents and remote MCP remain pending. Web is disabled unless explicitly configured; real model/Internet validation pending.

Phase 0.11 (reordered to prioritize application construction): first Universal Build Engine, 13 fixed offline build/test recipes, manifest/lockfile detection and individual approvals. Real toolchain smoke tests, dependency provisioning, safe artifact export, richer language analysis, exact persistent resume and remote MCP remain pending. No general shell or autonomous deployment.

Phase 0.12: reviewed episodic memory with project isolation, explicit shared scope, lexical retrieval and feedback-based ranking. Pending exact resume, automatic evidence-backed lesson candidates with review, team memory, isolated worktrees, remote MCP, real model benchmarks and advanced inference tuning.

Maintenance 0.12.1: reconcile generic file and metadata access, actual agent token limits, CI with locked PDF package, local offline diagnostics and preserve GGUF revision on normal repair. See [AUDIT-0.12.1.md](AUDIT-0.12.1.md). Prioritize real runtime acceptance tests and security controls before expanding remote MCP or autonomous writes.

Maintenance 0.12.2: same-run prefix cache, native metrics and explicit CPU/batch tuning. Next measure real task quality/time, optimize shared index and team slot affinity, adapt concurrency using measured throughput, then evaluate ngram/MTP. No new model.

0.13 integration foundation: shared incremental parse cache, reverse impact, optional CBM MCP config/pin, Firecrawl local adapter, within-run doc retrieval, skill suggestions, conservative measured team admission and experimental ngram flag. See INTEGRATIONS-0.13.md for license checks and remaining work. Pending persistent native graph/doc retrieval, actual external service tests, hardware calibration, event queue/worktrees, MTP and advanced learning. Prioritize real runtime acceptance.

0.14: reproducible local calibration suite and profile comparison, including exact synthetic output checks. Automatic application of profiles, real hardware measurements, GPU telemetry, MTP, persistent documentation, event-driven agents and further integrations remain pending.

0.15: reviewed persistent per-project public document excerpts, explicit save/retrieval, bounded lexical ranking and provenance/freshness. No full-document graph or semantic retrieval yet. Next 0.16 advanced local skill management and reviewed integrity checks. Real hardware/external integration tests, isolated worktrees, event queue, MTP and advanced learning remain pending.

0.16: local skill discovery, stack-aware ranking, review pins and opt-in strict dynamic skill loading; API regression fix. Remote registry/install, team-wide strict mode, reviewed reference/script bundles and real model tests remain pending. Next 0.17 event work items with local queue and explicit execution authorization.

0.17 foundation: operator-reviewed local event queue with deduplication, single running work item, read-only team execution and explicit interruption recovery. Remote authenticated ingestion, isolated write worktrees and PR publication remain pending. Next: safe measured speculative decoding and MTP feasibility.

0.18 foundation: isolated experimental speculative modes, GGUF MTP candidate inspection and comparable calibration profiles. No automatic activation, no actual hardware MTP validation. Next: measured feedback policy and representative acceptance suite; multimodal generation requires separate approved runtime/model.

0.19: local reviewed empirical strategy recommendation using matched tasks, measured round times and smoothed quality feedback. No autonomous weight training. Next: acceptance candidate and reproducible comparable evaluations; 1.0 release gated by real hardware, external integration and security acceptance.

0.20 acceptance candidate: fixed coding suite, independently staged verifier, balanced comparison protocol. Do not label 1.0 until real runtime, competitor and security acceptance gates in ACCEPTANCE.md pass. 2.0 remains separate optional multimodal work with real resource and model validation required.

0.20.0 Windows CI 48130520111 passed 153 tests. 0.20.1 continues original 1.0 gates: real Docker smoke phase 1 (Python/Node/Go), resource lock and Go temp-path fix. No training or second model. Remaining stacks, Windows real runtime, hardware comparison and security/recovery; then 2.0 multimodal.

0.20.1 Windows 154 tests passed; actual Python and Go Docker jobs successful; Node positive test executed but checker format mismatch. 0.20.2 fixes TAP and expands real smoke matrix to Rust build/test and .NET dependency-free compilation. Await actual CI; Maven, CMake and .NET unit test dependency provisioning remain open. Original roadmap retained.


0.20.2 verified Windows workflow 48133583438 and all five Linux Docker family jobs in workflow 48133583585 succeeded. 0.20.3 adds CMake C/C++ positive/negative smoke tests including compiler failure and rejection of empty test suites. Await actual CI; Maven offline plugin/test cache, .NET unit test dependencies, Windows Docker/WSL, actual model/hardware, security/recovery and competitor evaluations remain open. Original 1.0 and 2.0 gates unchanged.


0.20.3 all six Linux Docker family jobs in workflow 48134599580 succeeded; check Windows workflow separately. 0.20.4 adds fixed Maven/JUnit and .NET/MSTest offline dependency fixtures and exact local derived image IDs. Await CI before marking real recipes accepted; next Windows Docker/WSL, model/hardware, security/recovery and competitor evaluations. No change to model/training or original release gates.


0.20.4 verified all seven Linux Docker family jobs (48135143469) and Windows CI (48135143652). 0.20.5 adds an offline target Docker acceptance harness and report, with explicit approval and no downloads. Actual Windows Docker/WSL execution and model tests on the Lenovo still required. Next: review new CI, collect target report, continue isolated worktrees, exact recovery, security and comparative evaluations. Original release gates retained.


0.20.5 Windows CI 48142840831 and seven Linux Docker family jobs 48142841041 passed. 0.21.0 adds operator-controlled detached worktree creation, review and clean-only removal with actual local Git regression tests. Current teams remain read-only; next reviewed agent writes, conflict handling and recovery. Windows/Lenovo Docker and model acceptance remains required. No change to release gates.


0.21.0 Windows CI 48143553260 passed. 0.21.1 adds isolated writer teams using explicit disjoint file assignments, per-edit approval, source/worktree checks, shared adaptive inference and same-path review. No automatic merge or test execution within writer mode; real Qwen4 concurrent acceptance pending. Next: reviewed integration, conflict/recovery gates and target benchmarks. Original model and release gates unchanged.


0.21.1 Windows CI 48144524181 passed. 0.21.2 adds reviewed combined integration candidate, exact content/hash checks, conservative conflict rejection, and separately approved fixed offline build/test delegation. CLI only; actual candidate Docker and Qwen4 acceptance pending. Next persistent recovery, safe final integration/reversal, semantic conflict handling and target benchmarks. Original release gates unchanged.


0.21.2 Windows CI 48145130441 passed. 0.21.3 adds opt-in persistent writer boundaries with durable in-flight markers, revision checks, explicit recovery of unchanged worktrees, no restored approvals, and checkpoint deletion. Actual process interruption/target acceptance pending; exact model-context resume, final publication/reversal, semantic conflicts and security gates remain open. No model change.


Priority change: 0.21.3 Windows CI 48155802120 passed. 0.21.4 proposed Git delivery not committed. 0.22.0 prioritizes native local workspace selection and direct coding without Git. Worktrees remain optional. Next persistent recent workspace identity with explicit authorization, workspace-scoped chat history, reviewed terminal/host execution policy, interactive Windows acceptance; then safe Git delivery/reversal and other original gates. No model or hardware change.


0.22.0 CI 48157999464: 212/213 tests successful, temporary-root fixture error; installer/frontend validation skipped. 0.22.1 corrects fixture and implements optional persistent recents, stable external workspace IDs, scoped chat storage and legacy migration. Native folder reauthorization required each session. Next file explorer, reviewed terminal/host execution, preview, optional Git delivery and existing acceptance gates.


0.22.1 Windows CI 48158847246 passed. 0.22.2 adds bounded explorer and pins a Codex upstream architecture evaluation (CODEX-REFERENCE.md). Prioritize editor, reviewed terminal/process permissions, optional Codex harness compatibility experiment, native search and Windows sandbox; preserve offline Qwen4 and compare with baseline. Actual target and CI pending.


0.22.2 Windows CI 48159758202 passed. 0.22.3 adds manual editor and digest-bound review, extending the existing edit engine. Next reviewed terminal/process execution, upstream Codex compatibility experiment and sandbox evaluation, then optional native reuse. Actual Windows UI/model acceptance pending.


0.22.3 Windows CI 48160537195 and Docker CI 48160537190 passed. 0.22.4 adds native Codex sandbox acceptance probe and formal reuse-first rule. Next actual Codex binary acceptance in disposable Windows, llama.cpp Responses API contract checks and app-server compatibility before terminal integration. Existing Docker and local agent baseline unchanged.


0.22.4 Windows CI 48161428542 passed. 0.22.5 reuses native llama.cpp Responses endpoints with a bounded operator probe and no translator. Next actual model fixture and pinned Codex app-server integration experiment; terminal remains gated by real sandbox tests. No runtime/model change.


0.22.5 Windows CI 48162728995 passed. 0.22.6 implements native App Server stdio acceptance client, default handshake/ephemeral thread and optional fixed text turn. Actual Codex/Qwen4 compatibility, sandbox and process lifecycle acceptance required before terminal or production upstream engine. No new model.


0.22.6 Windows CI 48163624262 passed. 0.22.7 moves beyond mocked RPC by adding official release native executable CI against synthetic Responses in network-disabled Linux container. Verify result and fix release-specific compatibility before more adapters. Actual Qwen4, Windows sandbox and target acceptance still pending. No new model or terminal release.


0.22.7 actual native Codex Linux CI 48164401819 passed with synthetic provider. 0.22.8 extends actual executable CI to native fs and command RPCs under external Docker isolation. Next inspect real results, then process lifecycle/cancellation and real Windows sandbox + Qwen4 acceptance; no custom terminal backend, no production permission change.


0.22.8 Windows CI 48165131541 and native Codex CI 48165131547 passed (real native filesystem and buffered/streamed process fixtures under external container isolation). Permanent requirements: model independence, reuse-first, clean branded accessible interface. 0.22.9 adds configured model identity and initial frontend cleanup. Next native process lifecycle/cancellation acceptance, provider capabilities/verified model registry and safe reload, right utility panel and actual target validation. No Qwen4 replacement or terminal permission change.


0.22.9 Windows CI 48167238635 and native Codex CI 48167238608 passed. 0.23.0 establishes Windows functional parity as stable release gate and tests native Codex stdin/EOF, terminate, timeout and reuse in Linux isolation and Windows trusted fixed CI. Separate manual Windows terminal from protected autonomous execution; investigate upstream/ConPTY and protected Windows backend. No reduced Windows edition, no agent sandbox bypass, no WSL mandatory for native manual work. Next inspect native results, PTY/resize/Ctrl+C/process-tree and host security acceptance, then model registry and frontend panel. No model or production permissions change.


0.23.0 installer CI 48168291601 passed and Linux native lifecycle in 48168291610 passed; Windows native lifecycle failed on locked plugin clone index during cleanup, with individual checks unreported. 0.23.1 disables plugin sync only in acceptance config and fixes cleanup reporting. Verify both jobs before expanding PTY lifecycle; Windows parity remains mandatory. Model/UI/provider gates unchanged.


0.23.1 native lifecycle CI 48241979917 passed on Windows and Linux; general installer CI still running at inspection. 0.23.2 adds upstream PTY resize and Ctrl+C fixtures with child evidence on both platforms. Verify real results before proceeding to descendant cleanup, safe terminal integration, protected agent execution and model registry/utility panel. No model or hardware change.


0.23.2 native Windows/Linux CI 48242332152 passed including native PTY resize and Ctrl+C. 0.23.3 adds fixed descendant cleanup checks for terminate/timeout and session reuse. Verify results before manual terminal UI integration (separate authorization from agents, reviewed terminal component), then model registry and utility panel; native autonomous isolation and real target model acceptance remain gates.


0.23.3 native CI 48242647147 passed Linux but failed Windows process-tree readiness before termination. 0.23.4 corrects the plausible CRLF fixture defect and adds failure diagnostics, retaining strict observed descendant termination requirements. Verify rerun before terminal integration; model registry, provider switching and frontend remain subsequent work. Windows parity remains mandatory; no production permission change.


0.23.4 native Windows/Linux CI 48242995689 and installer 48242995719 passed. Windows descendant fixtures observed all three processes gone after terminate and timeout. 0.23.5 adds an actual manual terminal panel with native-confirmed external PowerShell/CMD window rooted in authorized workspace, fixed argv and filtered environment; no arbitrary HTTP shell input, no agent access and no claim of embedded terminal or sandbox. Eight mocked unit tests. New CI and interactive Windows acceptance pending. See MANUAL-TERMINAL.md.

Next: native Codex PTY client separation and maintained terminal renderer for embedded manual terminal, actual target desktop tests; then verified model catalog, safe model reload and right utility panel. Keep autonomous agent execution protected.


0.23.6 — 0.23.5 Windows CI 48244750743 passed. Implement actual read-only integrated execution output in collapsible terminal panel: only last approved single-agent isolated build/test result, bounded 16384 chars, output controls stripped, workspace-scoped browser display, no output persistence or new model tools, no raw command input. This is final buffered output, not live streaming or an interactive embedded shell. Preserve native manual PowerShell/CMD. Reuse xterm.js 5.5.0 MIT distribution (reference baseline, not latest), pin npm tarball SHA-512 from public package-lock evidence, download/verify/extract only exact JS/CSS/license at build time, bundle via existing static installer glob; no install scripts, CDN, runtime download or Node dependency for users. Source checkout without assets falls back to plain text. CI verifies asset provisioning and compilation; actual browser/desktop interaction still pending. Six new unit tests. Future interactive embedded terminal needs dedicated desktop authorization/transport, connection loss and cleanup acceptance; never expose unrestricted HTTP shell input or remove agent isolation.


0.23.7 — 0.23.6 Windows installer CI 48245539132 and all seven Linux container family jobs 48245539124 passed, including verified offline xterm assets. Add source-checkout-only single-owner incremental native PTY client adapter codex_pty_channel.py reusing the existing upstream RPC correlation and output bounds. Ordered base64 frames (max 4096 bytes per stream), no duplicate bytes, bounded polling, input/resize validation, final exit only after all buffered bytes consumed, explicit idempotent native close. Real fixed interactive fixture requires readiness output before input, two sequential input/output rounds, child-observed resize, exact byte reconstruction and connection reuse. Additional explicit PTY close fixture; four simulated regression tests. No browser route or arbitrary shell launch, no new production permissions/dependencies, no model inference, no packaging of this CI adapter as a production service. Linux externally isolated; Windows trusted fixed unsandboxed fixture. Actual CI pending. Still need dedicated native operator session authorization and transport, browser renderer input/byte integration, disconnect and process-tree cleanup acceptance before interactive embedded terminal on real projects. Existing panel remains read-only build/test output and external native consoles.


0.23.8 — 0.23.7 native Windows/Linux CI 48246469618 and installer 48246469568 passed. New final native acceptance stage starts a fixed three-generation PTY tree, independently observes three active PIDs, closes the client stdin pipe (EOF) without terminate RPC, and checks that all three become inactive within five seconds, before the 15-second native timeout and before fallback transport cleanup. Verify startup within five seconds; report inactive zombies separately from reaped/missing PIDs. Do not mask failures with the existing Stdio.close fallback; this remains a fixed disposable CI fixture only, not a guarantee of abrupt host kill, detached descendants, browser disconnect, or sandbox enforcement. Four additional regression tests cover EOF observation, surviving descendant, initial activity and strict PTY marker parsing. New actual CI pending. No new browser endpoint, agent privilege, production terminal, model or hardware dependency. Next: dedicated local operator authorization, lease/session lifecycle and separately authenticated renderer transport; actual target desktop tests remain required.


0.23.9 — 0.23.8 actual native Windows/Linux CI 48251435990 passed. Windows PTY EOF test observed all three fixed PIDs gone in 0.026 s without terminate RPC or fallback cleanup; fixture timing is not a general performance guarantee. Installer run 48251435975 was still running when inspected. Add reusable in-process TerminalSession lease, source-checkout acceptance only: trusted caller resolves workspace, requests explicit confirmation before channel creation, revalidates workspace, issues random 256-bit capability bound to workspace, enforces single RPC owner, monotonic idle/absolute expiry, explicit authenticated heartbeat (polls do not renew), and revokes before native close. No raw RPC dispatch or browser route. Cleanup failure is explicit; owner must invoke expiry periodically and clean transport on error. Test synthetic approval only, actual native dialog integration pending. Nine unit tests; native fixed PTY tree lease-expiry check verifies all three PIDs inactive, cross-workspace request and expired credential denied, and connection reuse. Real CI pending. No production authorization claim, no automatic watchdog yet, no general command execution or native agent sandbox validation. Next wire a dedicated operator-only local session owner and renderer transport, with actual desktop authorization, independent watchdog and browser disconnect tests. No new runtime dependencies or hardware changes.


0.24.0 — 0.23.9 native Windows/Linux CI 48251812685 and installer 48251812697 succeeded. Add source-checkout-only TerminalSupervisor: dedicated single-owner worker, bounded 16-item typed request queue, independent monotonic session-expiry checks even without client traffic, credential handoff only to trusted caller, explicit shutdown/join and cleanup-failure reporting. Inflight ambiguous timeout stops session rather than replaying terminal input; queued cancelled requests are skipped. Six unit tests. Native fixed three-generation PTY test leaves client completely idle and independently verifies automatic expiry, all three PIDs inactive, stale input denied and connection reuse. Actual CI pending. No new HTTP route, no arbitrary command execution, no real native desktop authorization or browser connection yet. The worker is cooperative, not a hard watchdog against blocked native RPCs; the trusted transport owner must still handle failed cleanup. Existing 16 KiB fixture output cap, fixed process runtime and CI transport remain. Next: renderer bridge with dedicated desktop authorization, production transport limits and actual desktop acceptance; model catalog and code/preview panels remain scheduled. No extra inference model or hardware dependency.


0.24.1 — 0.24.0 native CI 48287397489 and Windows installer CI 48287397287 passed. Prioritize Codex-style workspace layout: real nonmodal right-hand file dock alongside the existing project/thread navigation and central chat; reuse the current explorer listing/search/preview and reviewed manual editor (no replacement engine or new API). Existing logo and light/dark palette retained, collapsible desktop navigation with local preference, workspace/thread header and active-thread indicator, responsive overlay on narrower screens. File selection stays visible alongside chat on desktop; mobile attachment returns to composer. Workspace switching invalidates stale explorer requests and reloads the authorized project. Manual edit and diff approval remain modal and digest-checked; terminal remains existing read-only result panel and external manual consoles. New CI pending; no browser screenshots or interactive desktop acceptance claimed. Next: independently authorized xterm/Codex production bridge remains a release gate; visible model catalog and safe runtime reload, integrated editor/diff and application preview remain scheduled. No new runtime dependencies or hardware requirements.


0.24.2 — Add a real read-only local model catalog accessible from the workspace header (Codex-style model affordance, not a model switch). Reuse the existing explicit startup alias and authenticated loopback client. GET /api/models/catalog reports advertised, missing configured alias, empty, unreachable, malformed, or oversized catalog; no arbitrary endpoints, no raw provider metadata, no fallback to another alias. Status discovery uses a 5-second socket-operation timeout and 256 KiB response bound, at most 256 rows. These are not a strict end-to-end wall-clock guarantee. UI marks the startup-selected alias and explicitly distinguishes advertisement from weight installation, loading and tested inference. Refresh does not change model, initiate inference, download weights or modify cache. Five new model-policy unit tests; installer version updated. 0.24.1 CI 48356604862 was still running when inspected. New CI and interactive Lenovo/browser acceptance pending. Safe runtime reload and dedicated authorized interactive terminal remain separate gates. No new runtime dependencies or hardware requirements.


0.24.3 — 0.24.2 native CI 48357115640 and Windows installer CI 48357115808 succeeded. Reorder immediate roadmap to support first Lenovo text-model acceptance while its vision projector downloads. Add operator-triggered 'Probar modelo de texto' to existing catalog, reusing fixed calibration_engine copy case (exact JSON response), model identity, local API and inference lock; no arbitrary prompt, model choice, files, download, external provider or vision requirement. Strict same-origin + consent, launcher authentication, refuse active cached agent owner, check reported slots idle before token budget and again before clearing temporary slot; shared Studio inference lock, not exclusive against external local clients. Native timings only when returned, no invented values; show exact response pass/fail, request elapsed, reported generation/prompt throughput, token counts and context. This is one synthetic structured-text test, not a coding/vision benchmark or proof of loaded weight identity. No permanent performance result or automatic settings changes; temporary slot cache erased before and after the test, persistent cache files and chats retained. Four new regression tests. UI uses existing catalog modal, no new runtime dependencies. CI and real Lenovo acceptance pending. Interactive embedded terminal bridge remains next planned release gate; not replaced by calibration UI.


0.24.4/0.24.5 — Lenovo blocking bug: single agent returned ValueError and no plan. Strict action parsing with one repair attempt, bounded local diagnostics (raw output may include private data), plan schema, shorter first prompt, template thinking disabled when supported, per-call native timings. 0.24.5 exposes running/cancelling, releases agent state lock during inference, uses a fixed-loopback socket with cancellation and shared 300s per-step deadline including repairs, polls status in the UI, discards late actions after cancellation. Checks reported slot idle before inference and after disconnect; warns if cleanup not confirmed. No claim that disconnect immediately stops native generation, and external clients or other routes still require care; stop during approved non-inference tool execution remains cooperative. Existing explicit write approval retained. Scripted disk regression plus concurrent cancellation test; real Lenovo Qwen4 and browser acceptance still required. CI pending. No changes to model weights. References: pinned Codex turn status/interrupt and tool router, llama.cpp b12973 server README schema and chat_template_kwargs.
