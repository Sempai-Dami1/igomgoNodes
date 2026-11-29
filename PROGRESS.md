# Progress

Status legend: ⬜ not started · 🟨 in progress · ✅ done · ⏸ deferred

## Phase 0 — Planning
- ✅ Repository created and published
- ✅ Planning docs: AGENTS, CONCEPT, PROGRESS, SECURITY, FUTURE
- ✅ Decisions in [CONCEPT.md §9](./CONCEPT.md#9-decisions) — editor, feedback, users/saving,
  distribution (GitHub), and audio delay/echo inside the node
- ✅ Python 3.14 project venv (`.venv`) with dependencies installed

## Phase 1 — Scaffolding
- ✅ `pyproject.toml` (package `igomgo_nodes`, extras: `ui`, `examples`, `dev`);
  `supabase` extra deferred
- ✅ `.gitignore` (venv, `__pycache__`, `.streamlit/secrets.toml`, `.env`)
- ✅ `ruff`, `pytest`, Pyright config; CI workflow `.github/workflows/ci.yml`
  (lint, format check, Pyright, pytest on Python 3.11 + 3.14)
- ✅ `app.py` placeholder canvas (3 draggable nodes, click-to-select) + `AppTest` smoke test
- ✅ `.streamlit/config.toml` (25 MB upload cap) and `requirements.txt` for Community Cloud
- ✅ First deploy to Streamlit Community Cloud (confirmed by project owner)

## Phase 2 — Core model (`core/`)
- ✅ `PortSpec`, `NodeSpec`, `BaseNode`, node registry (validated specs, consumer processing,
  explicit registration, focused unit tests)
- ✅ `Graph`, `Edge`, `NodeInstance`, positions, `GraphPolicy`, `LoopPolicy`
  (structural validation, finite positive loop limits, JSON round-trip tests)
- ✅ Validation: port connection limits, node input/output limits, dtype compatibility
  (`Graph.validate_connections(registry)`, directional ports, fan-in/out, minimums, wildcard types)
- ✅ Cycle detection (SCC) + single graph-level feedback permission check
  (iterative traversal, self-loops, component ordering, long-chain/cycle tests)
- ✅ Virtual spiral: `Graph.unroll(n)` expands cycles into an acyclic chain
  (explicit feedback boundaries, first-pass external inputs, final-pass outputs,
  independent copies, exact node/edge cap tests)
- ✅ Executor: topological run of unrolled graph, timeout, snapshot capture
  (spawned worker termination, ordered fan-in, iteration context, complete-pass snapshots,
  explicit consumer errors, snapshot-count and retained-result limits)
- ✅ Versioned JSON serialization + round-trip tests (`loads_graph`/`dumps_graph`,
  strict schema-v1 import, registry resolution, size/count limits, explicit migration policy)

## Phase 3 — Streamlit editor (`ui/`)
- ✅ `EditorAdapter` over `streamlit-flow-component` (session-owned core graph)
- ✅ Palette, drag/reposition, tap-select + inspector movement, connect/disconnect
  (literal tap-on-canvas placement deferred by agreement; see FUTURE.md)
- ✅ Inspector panel (Pydantic parameter-schema forms, port details, validated edits)
- ✅ Optional tablet/desktop focus mode with Setup, Canvas, Node, and Graph tabs;
  original layout remains the default
- ✅ Red node/connection selection and on-screen deletion implemented, including dedicated
  selected-item controls on the Canvas tab; highlighting confirmed locally and hosted.
  Keyboard Delete deferred.
- ✅ Consumer-schema settings for per-instance incoming-edge limits and direct self-loop modes,
  with node-level feedback-boundary selection and a bounded logic consumer example
- ✅ Rule feedback in UI (transactional rejected connections, loop policy and boundary controls,
  explicit run-readiness validation; incomplete graphs allowed during editing)
- ⏸ Double-click / double-tap edge deletion and drag-to-rewire gestures deferred to a
  custom canvas; see FUTURE.md
- ⏸ Double-click node navigation in focus mode deferred until a suitable canvas supports it;
  see FUTURE.md

## Phase 4 — Proof-of-concept examples
- ✅ Logic gates demo (constant, NOT, AND, OR, XOR; run and inspect outputs)
- ✅ Audio: WAV upload → gain / low-pass / delay → waveform (in/out) + player + WAV export
  (generated sample, bounded decoding, additive sample feedback, explicit clipping warning)
- ✅ Audio feedback: generated tone or WAV → eight-pass additive direct graph loop → WAV,
  with a loopback icon, configurable delay/decay, bounded duration, and waveform/playback previews
- ✅ Image: upload → grayscale / blur / invert → input + final display + PNG export
  (generated sample, bounded PNG/JPEG decode to RGB)
- ✅ Image feedback example: 64×64 generated input → 32-pass direct blur loop → PNG,
  with a built-in loopback icon, in-memory iteration review and adjustable browser playback;
  MP4 deferred
- ✅ Electronic components: symbolic nodes (no simulation)
- ✅ Electronics feedback: bounded numerical square-root example with iteration review
  and an illustrative op-amp/multiplier feedback icon (not a circuit simulator)
- ✅ Gallery execution and decoded-input caching; runtime payloads separate from graph JSON;
  graph/input changes invalidate displayed results; consumer/media errors shown explicitly
- ⏸ Manual graph-wide tap/click iteration stepping recorded in FUTURE.md
  (requires resumable state and synchronization without replaying prior passes)

## Phase 5 — Storage (anonymous, local)
- ✅ `GraphStore` byte interface and versioned editor document, including feedback boundaries
- ✅ `BrowserFileStore`: sidebar download and validated upload, transactional editor replacement
- ✅ `LocalJsonStore` for local `streamlit run` use (confined names, bounded reads, atomic writes)
- ⏸ Supabase (`SupabaseStore`, anonymous sign-ins, RLS, private buckets) — see FUTURE.md

## Phase 6 — Release
- ✅ Consumer guide: install, implement a node, execute connected graphs, bounded feedback,
  editor integration, and storage
- 🟨 Demo deployed to Streamlit Community Cloud; anonymous access verification pending
- ✅ Tag v0.1.0 (consumers install via `git+https://github.com/Sempai-Dami1/igomgoNodes.git@v0.1.0`)

## 2026-11-26 - Per-node iteration limits for direct feedback loops

- Added an optional framework-owned node override. The graph maximum is both
  the inherited count and the ceiling. The inspector offers an override for
  an active, independent self-loop and identifies the node if a lower graph
  maximum would invalidate its override.
- Unrolling uses each loop's effective count and passes its last output
  downstream. Multi-node cycles use the graph policy. Capture frequency and
  the executor's time and resource limits remain shared.
- Verified independent 3- and 8-pass loops, downstream outputs, browser-file
  round trips, and inheritance from files without overrides. ImageLab's local
  smoke test configured a three-pass blur and verified three captures.
- Graph exports use schema v2. Core and editor imports migrate existing schema-v1
  graphs to v2 with inherited feedback limits. Use the pinned revision in the
  [ImageLab handoff](./docs/imagelab-handoff.md) for consumer adoption.
- The local ImageLab running-app check set an override, ran Feedback blur,
  and displayed iteration 3.

### Named-port canvas connections

- Drag from an output bubble to a named input. Ctrl+click or tap the output,
  then click or tap the input to add another connection. Canvas connections use
  the same transactional validation as the Connections panel.
- Verified both Blend inputs can be deleted and recreated in a local browser
  session using ImageLab node definitions. Verified Ctrl+click and touch fan-out,
  and that exceeding the output limit preserves existing edges.

### Work From Canvas

- Implemented ImageLab's file-action request as an opt-in editor API with an
  on-by-default **Work From Canvas** switch when ports are configured. Consumers
  receive the node ID, bubble direction, and named port and render the file panel.
- Demonstrated source assignment and selected-node downloads in the image and
  audio gallery. Each example has a bounded session library labeled
  **Source A** through **Source Z**. Removing a file clears its assignments.
  Either bubble on a source node opens its picker when no wire is armed.
- The gallery checks the current graph, input data, and source revision before
  offering a download. File data and assignments stay outside graph JSON.
- Drag connections, Ctrl+click fan-out, and standalone file controls remain
  available. File-enabled outgoing bubbles have a **Connect** button for tap and
  keyboard wiring. See the [consumer guide](./docs/consumer-guide.md#work-from-canvas).
- Verified in Chromium with Image blender. Assigned two files, reused one on
  both branches, removed it to clear both assignments, checked stale-download
  handling, downloaded a fresh PNG, and rewired a named port with Ctrl+click.
- ImageLab adopted the API in its own app. A fresh ImageLab process opened the
  source picker from the incoming connector, assigned Source A, and ran through
  to an available PNG download. The framework suite passed 253 tests, and
  ImageLab passed 91 tests.

- Implemented the expanded ImageLab request in the framework. Work From Canvas
  now offers Clear, Add, Edit, Analyze, Clone, and both composite actions.
  Composite ports derive from the graph boundary, and editor file version 2
  preserves the composite catalog when saved with the registry. Existing editor
  files still load. See the [consumer guide](./docs/consumer-guide.md#canvas-controls-and-composites)
  for application wiring.

- Added **Edit Composite Node** with a modal canvas and nested editing.
  Nested saves stage changes in the parent draft. The top-level save preserves
  type IDs and validates dependent graphs and existing wires before applying
  the changes.

- 2026-11-29 checkpoint. The project owner confirmed the expanded Work From
  Canvas controls and editing both Level 1 and nested composites. All four
  gallery presets ran in Streamlit. The framework suite passed 265 tests,
  and Ruff and Pyright passed.

### Composite gallery examples

- Added runnable Level 1 and Level 2 composites for audio and images. Filtered
  Echo nests Tone Shaper. Soft Monochrome Blend combines its nested processed
  branch with the original image.
- Gallery downloads and browser workspace saves include composite definitions.
  The run fingerprint includes the catalog so nested edits refresh results.

### Audio mixer example

- The Audio mixer gallery example feeds two independent WAV inputs into required ports `a` and `b`.
- Mixes matching WAV buffers sample by sample with equal weights. Includes two generated samples and separate uploads.
- The mixer icon shows two signals combining into one. Canvas cards place inputs on the
  left, the icon and title in the center, and outputs on the right.

### Image blender example

- Two independent image sources feed required ports `a` and `b`. The blend value runs from A-only at -1 through equal weights at 0 to B-only at 1.
- The gallery includes matching-size generated samples, separate uploads, and an icon showing two image layers combining.
