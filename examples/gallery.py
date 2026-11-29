"""Streamlit-only previews and delivery for the small consumer examples."""

import base64
import hashlib
import json

import numpy as np
import plotly.graph_objects as go
import soundfile as sf
import streamlit as st
from numpy.typing import NDArray
from PIL import Image
from streamlit.components.v2 import component as component_v2

from igomgo_nodes.core import (
    ExecutionError,
    Executor,
    Graph,
    NodeRegistry,
    RunResult,
)
from igomgo_nodes.storage import BrowserFileStore
from igomgo_nodes.ui import CanvasFileActions, EditorAdapter, PortAction, SourceFiles, render_editor

from . import audio_poc, composite_poc, electronics_poc, image_poc
from .editor_demo import demo_graph, demo_registry

BROWSER_STORE = BrowserFileStore()
_AUDIO_EXAMPLES = ("Audio", "Audio mixer", "Audio feedback", *composite_poc.AUDIO_EXAMPLES)
_IMAGE_EXAMPLES = ("Image", "Image blender", "Image feedback", *composite_poc.IMAGE_EXAMPLES)
_TWO_INPUT_EXAMPLES = ("Audio mixer", "Image blender")
_MEDIA_ERRORS = (ValueError, KeyError, OSError, sf.LibsndfileError, Image.DecompressionBombError)
EXAMPLES = (
    "Logic",
    *_AUDIO_EXAMPLES,
    *_IMAGE_EXAMPLES,
    "Electronics",
    "Electronics feedback",
)


def editor_key_for(name: str) -> str:
    return "editor" if name == "Logic" else f"editor_{name.lower().replace(' ', '_')}"


_FRAME_PLAYER = component_v2(
    "igomgo_image_feedback_player",
    html="""
        <div>
          <img id="frame" width="320" alt="Feedback iteration image">
          <p id="status" role="status">Loading feedback frames...</p>
          <button id="previous" type="button" disabled>Previous</button>
          <button id="play" type="button" disabled>Play</button>
          <button id="next" type="button" disabled>Next</button>
          <label>Playback speed (frames per second)
            <input id="fps" type="number" min="1" max="60" step="1" value="32">
          </label>
          <p><label>Choose iteration
            <input id="position" type="range" min="0" value="0" disabled>
          </label></p>
        </div>
    """,
    js="""
        const players = new WeakMap();
        export default function({data, parentElement}) {
          const previousPlayer = players.get(parentElement);
          if (previousPlayer) previousPlayer();
          const image = parentElement.querySelector("#frame");
          const status = parentElement.querySelector("#status");
          const previous = parentElement.querySelector("#previous");
          const next = parentElement.querySelector("#next");
          const play = parentElement.querySelector("#play");
          const fps = parentElement.querySelector("#fps");
          const position = parentElement.querySelector("#position");
          const frames = data.frames;
          previous.disabled = next.disabled = play.disabled = position.disabled = true;
          status.textContent = "Loading feedback frames...";
          let index = -1;
          let timer = null;
          let active = true;
          let started = null;
          let startIndex = 0;

          function show(i) {
            const target = Math.max(0, Math.min(i, frames.length - 1));
            if (target === index) return;
            index = target;
            image.src = frames[index].src;
            image.alt = `Feedback iteration ${frames[index].iteration}`;
            status.textContent =
              `Iteration ${frames[index].iteration} (${index + 1}/${frames.length})`;
            position.value = String(index);
          }
          function stop() {
            if (timer !== null) cancelAnimationFrame(timer);
            timer = null;
            play.textContent = "Play";
          }
          function tick(now) {
            if (!fps.checkValidity()) { stop(); fps.reportValidity(); return; }
            if (started === null) started = now;
            const nextIndex = startIndex + Math.floor((now - started) * fps.valueAsNumber / 1000);
            show(nextIndex);
            if (nextIndex >= frames.length) { stop(); return; }
            timer = requestAnimationFrame(tick);
          }
          previous.onclick = () => { stop(); show(index - 1); };
          next.onclick = () => { stop(); show(index + 1); };
          position.oninput = () => { stop(); show(Number(position.value)); };
          fps.onchange = () => { if (timer !== null) stop(); };
          play.onclick = () => {
            if (timer !== null) { stop(); return; }
            if (!fps.checkValidity()) { fps.reportValidity(); return; }
            if (index === frames.length - 1) show(0);
            startIndex = index;
            started = null;
            play.textContent = "Pause";
            timer = requestAnimationFrame(tick);
          };
          position.max = String(frames.length - 1);
          const images = frames.map(() => new Image());
          const loaded = images.map((preload, i) => new Promise((resolve, reject) => {
            preload.onload = resolve;
            preload.onerror = reject;
            preload.src = frames[i].src;
          }));
          Promise.all(loaded).then(() => {
            if (!active) return;
            previous.disabled = false;
            next.disabled = false;
            play.disabled = false;
            position.disabled = false;
            show(0);
          }).catch(() => {
            if (active) status.textContent = "Unable to load feedback frames.";
          });
          const dispose = () => { active = false; stop(); };
          players.set(parentElement, dispose);
          return () => {
            if (players.get(parentElement) === dispose) {
              dispose();
              players.delete(parentElement);
            }
          };
        }
    """,
)


def example_graph(name: str, *, include_composites: bool = True) -> tuple[Graph, NodeRegistry]:
    if name in composite_poc.AUDIO_EXAMPLES:
        return composite_poc.audio(name, include_composites=include_composites)
    if name in composite_poc.IMAGE_EXAMPLES:
        return composite_poc.image(name, include_composites=include_composites)
    if name == "Logic":
        return demo_graph(), demo_registry()
    if name == "Audio":
        return audio_poc.demo()
    if name == "Audio feedback":
        return audio_poc.feedback_demo()
    if name == "Audio mixer":
        return audio_poc.mixer_demo()
    if name == "Image":
        return image_poc.demo()
    if name == "Image feedback":
        return image_poc.feedback_demo()
    if name == "Image blender":
        return image_poc.blender_demo()
    if name == "Electronics":
        return electronics_poc.demo()
    if name == "Electronics feedback":
        return electronics_poc.feedback_demo()
    raise ValueError(f"Unknown example: {name}")


def restore_example(name: str, payload: bytes) -> EditorAdapter:
    _, registry = example_graph(name, include_composites=False)
    document = BROWSER_STORE.deserialize(payload, registry)
    editor = EditorAdapter(Graph(), registry)
    editor.replace_graph(
        document.graph, frozenset(document.feedback_edge_ids), composites=document.composites
    )
    return editor


@st.cache_data(max_entries=4, show_spinner=False)
def audio_input(data: bytes) -> audio_poc.AudioBuffer:
    return audio_poc.decode_wav(data)


@st.cache_data(max_entries=4, show_spinner=False)
def image_input(data: bytes) -> NDArray[np.uint8]:
    return image_poc.decode_image(data)


@st.cache_data(max_entries=4, show_spinner=False)
def feedback_image_input(data: bytes) -> NDArray[np.uint8]:
    return image_poc.feedback_image(data)


def _decode(name: str, data: bytes) -> object:
    if name in _AUDIO_EXAMPLES:
        return audio_input(data)
    if name == "Image feedback":
        return feedback_image_input(data)
    return image_input(data)


@st.cache_data(max_entries=4, show_spinner=False)
def run_example(
    name: str,
    document: str,
    data: bytes,
    feedback: tuple[str, ...],
    data_b: bytes = b"",
    assigned: dict[tuple[str, str], bytes] | None = None,
) -> RunResult:
    _, registry = example_graph(name, include_composites=False)
    loaded = BROWSER_STORE.deserialize(document.encode("utf-8"), registry)
    graph = loaded.graph
    if loaded.composites:
        registry = registry.with_composites(loaded.composites)
    inputs: dict[str, dict[str, object]] = {}
    if name in (*_AUDIO_EXAMPLES, *_IMAGE_EXAMPLES):
        types = {node.node_id: node.type_id for node in graph.nodes}
        domain = "audio" if name in _AUDIO_EXAMPLES else "image"
        if types.get("input") != f"{domain}.input" or types.get("output") != f"{domain}.output":
            raise ValueError(
                "Keep the demo's original input and output nodes to preview/export media"
            )
        media = {("input", "data"): data}
        if name in _TWO_INPUT_EXAMPLES:
            if types.get("input-b") != f"{domain}.input":
                raise ValueError("Keep the original input B node to run this example")
            media["input-b", "data"] = data_b
        media.update(assigned or {})
        connected = {(edge.dst_node, edge.dst_port) for edge in graph.edges}
        for (node, port), contents in media.items():
            if (node, port) not in connected:
                inputs.setdefault(node, {})[port] = _decode(name, contents)
    return Executor().run(graph, registry, inputs=inputs, feedback_edge_ids=frozenset(feedback))


def waveform(audio: audio_poc.AudioBuffer) -> go.Figure:
    stride = max(1, (len(audio.samples) + 1999) // 2000)
    indexes = np.arange(0, len(audio.samples), stride)
    figure = go.Figure()
    for channel in range(audio.samples.shape[1]):
        figure.add_scatter(
            x=indexes / audio.sample_rate,
            y=audio.samples[indexes, channel],
            mode="lines",
            name=f"Channel {channel + 1}",
        )
    figure.update_layout(
        xaxis_title="Seconds",
        yaxis_title="Amplitude",
        height=230,
        margin={"l": 10, "r": 10, "t": 10, "b": 10},
    )
    return figure


def _show_input(name: str, data: bytes, *, source: str = "") -> None:
    if name in _AUDIO_EXAMPLES:
        st.subheader(f"Input {source} waveform" if source else "Input waveform")
        audio = audio_input(data)
        st.plotly_chart(
            waveform(audio),
            key=f"input_waveform{source}",
            width="stretch",
            alt="Input audio waveform by channel",
        )
        st.audio(audio_poc.encode_wav(audio), format="audio/wav", alt="Input audio playback")
        st.caption(
            "WAV: up to 5 seconds, mono/stereo, 8-48 kHz. "
            "Waveforms show at most 2,000 points/channel."
        )
        if name == "Audio feedback":
            st.caption(
                "By default, eight graph passes add up to seven echoes "
                "(300 ms apart, halving each time). "
                "Output keeps the input length, so echoes beyond its end are truncated."
            )
    elif name in _IMAGE_EXAMPLES:
        st.subheader(f"Input {source} image" if source else "Input image")
        st.image(
            feedback_image_input(data) if name == "Image feedback" else image_input(data),
            caption="Decoded RGB input",
            width=360,
            alt="Input image before processing",
        )
        if name == "Image feedback":
            st.caption("Input is reduced to at most 64 × 64 pixels for feedback preview.")
        st.caption("PNG/JPEG: up to 262,144 pixels and 5 MiB. Effects use RGB.")
    elif name == "Electronics":
        st.info(
            "Symbolic labels only. No circuit simulation, current calculation "
            "or real-world design advice."
        )
    elif name == "Electronics feedback":
        st.info(
            "Idealized numerical square-root iteration, not a circuit simulation. "
            "Set the input value in the Number input node; the starting estimate is 1. "
            "Some inputs need more passes for an accurate estimate."
        )


def _show_result(name: str, result: RunResult) -> None:
    if result.timed_out:
        st.warning("Run stopped at timeout. Only completed passes are available.")
    else:
        st.success("Run complete.")
    if name in _AUDIO_EXAMPLES:
        value = result.outputs.get("output", {}).get("data")
        if value is None and result.timed_out:
            st.warning("No final WAV was completed.")
            return
        if not isinstance(value, audio_poc.AudioBuffer):
            raise ValueError("The output node did not produce audio")
        st.subheader("Output waveform")
        st.plotly_chart(
            waveform(value),
            key="output_waveform",
            width="stretch",
            alt="Processed audio waveform by channel",
        )
        if np.max(np.abs(value.samples)) > 1:
            st.warning(
                "Output exceeds full scale. Playback/export clips to [-1, 1]; reduce gain/feedback."
            )
        encoded = audio_poc.encode_wav(value)
        st.audio(encoded, format="audio/wav", alt="Processed audio playback")
        st.download_button("Download output WAV", encoded, "igomgo-output.wav", mime="audio/wav")
    elif name in _IMAGE_EXAMPLES:
        pixels = result.outputs.get("output", {}).get("data")
        if pixels is None and result.timed_out:
            st.warning("No final image was completed.")
        elif not isinstance(pixels, np.ndarray):
            raise ValueError("The output node did not produce an image")
        else:
            st.subheader("Final image")
            st.image(
                pixels,
                caption="Final chain output",
                width=360,
                alt="Final image after processing",
            )
            st.download_button(
                "Download output PNG",
                image_poc.encode_png(pixels),
                "igomgo-output.png",
                mime="image/png",
            )
    elif name == "Electronics":
        st.subheader("Symbolic output")
        value = result.outputs.get("output", {}).get("data")
        if value is not None:
            st.code(str(value), language=None)
        elif not result.timed_out:
            raise ValueError("The symbolic output node is missing")
    elif name == "Electronics feedback":
        value = result.outputs.get("output", {}).get("estimate")
        if value is None and result.timed_out:
            st.warning("No final estimate was completed.")
        elif not isinstance(value, float):
            raise ValueError("The output node did not produce a square-root estimate")
        else:
            st.subheader("Square-root estimate")
            st.code(f"{value:.12g}", language=None)
    else:
        st.subheader("Logic values")
        st.json(result.outputs)
    if result.snapshots:
        st.subheader("Captured feedback passes")
        st.caption("Review of completed runs, not manual execution stepping.")
        if name == "Image feedback":
            frames: list[dict[str, object]] = []
            for snapshot in result.snapshots:
                if "blur" not in snapshot.outputs:
                    continue
                pixels = snapshot.outputs["blur"].get("data")
                if not isinstance(pixels, np.ndarray):
                    raise ValueError("The feedback blur did not produce an image")
                encoded = base64.b64encode(image_poc.encode_png(pixels)).decode("ascii")
                frames.append(
                    {"iteration": snapshot.iteration, "src": f"data:image/png;base64,{encoded}"}
                )
            if frames:
                _FRAME_PLAYER(data={"frames": frames}, key="image_feedback_player")
            else:
                st.info("No feedback blur frames were captured in this run.")
        rows: list[dict[str, object]] = []
        for snapshot in result.snapshots:
            row: dict[str, object] = {
                "component": ", ".join(snapshot.component),
                "iteration": snapshot.iteration,
            }
            if name == "Electronics feedback" and "sqrt" in snapshot.outputs:
                state = snapshot.outputs["sqrt"].get("data")
                if not isinstance(state, electronics_poc.SquareRootState):
                    raise ValueError("The square-root estimator did not produce an estimate")
                row["input"] = state.radicand
                row["estimate"] = state.estimate
            rows.append(row)
        st.dataframe(rows, hide_index=True)


def _setup() -> tuple[str, str, EditorAdapter, bytes, bytes, bool]:
    name = st.selectbox(
        "Example",
        EXAMPLES,
        key="gallery_example",
    )
    editor_key = editor_key_for(name)
    if editor_key not in st.session_state:
        graph, registry = example_graph(name)
        editor = EditorAdapter(graph, registry)
        if name == "Image feedback":
            editor.set_feedback_edges(frozenset({image_poc.FEEDBACK_EDGE_ID}))
        elif name == "Audio feedback":
            editor.set_feedback_edges(frozenset({audio_poc.FEEDBACK_EDGE_ID}))
        elif name == "Electronics feedback":
            editor.set_feedback_edges(frozenset({electronics_poc.FEEDBACK_EDGE_ID}))
        if name in (*composite_poc.AUDIO_EXAMPLES, *composite_poc.IMAGE_EXAMPLES):
            editor.select_node("composite")
        st.session_state[editor_key] = editor
    editor: EditorAdapter = st.session_state[editor_key]
    st.subheader("Graph file")
    try:
        graph_file = BROWSER_STORE.serialize(
            editor.graph, editor.feedback_edge_ids, registry=editor.registry
        )
    except (ValueError, KeyError) as error:
        graph_file = None
        st.error(f"Cannot save this graph: {error}")
    if graph_file is not None:
        st.download_button(
            "Download graph",
            data=graph_file,
            file_name=f"{name.lower()}-graph.igomgo.json",
            mime="application/json",
            key=f"{editor_key}_graph_download",
        )
    uploaded_graph = st.file_uploader(
        "Load graph",
        type=["json"],
        key=f"{editor_key}_graph_upload",
    )
    loaded_hash_key = f"{editor_key}_loaded_graph_hash"
    if uploaded_graph is None:
        st.session_state.pop(loaded_hash_key, None)
    else:
        uploaded_bytes = uploaded_graph.getvalue()
        uploaded_hash = hashlib.sha256(uploaded_bytes).hexdigest()
        if st.session_state.get(loaded_hash_key) != uploaded_hash:
            try:
                editor = restore_example(name, uploaded_bytes)
                st.session_state[editor_key] = editor
                st.session_state[loaded_hash_key] = uploaded_hash
                st.session_state.pop(f"{editor_key}_last_run", None)
                st.session_state.pop(f"{editor_key}_canvas_file", None)
                if sources := st.session_state.get(f"{editor_key}_sources"):
                    sources.retain_endpoints(set())
                st.success("Graph loaded.")
            except (ValueError, KeyError, OSError) as error:
                st.error(f"Graph not loaded: {error}")
    data = b""
    data_b = b""
    using_sample = False
    if name in (*_AUDIO_EXAMPLES, *_IMAGE_EXAMPLES):
        label = "WAV input" if name in _AUDIO_EXAMPLES else "Image input"
        file_types = ["wav"] if name in _AUDIO_EXAMPLES else ["png", "jpg", "jpeg"]
        upload = st.file_uploader(
            f"{label} A" if name in _TWO_INPUT_EXAMPLES else label,
            type=file_types,
            key=f"{name}_upload",
        )
        data = (
            upload.getvalue()
            if upload is not None
            else audio_poc.feedback_sample_wav()
            if name in ("Audio feedback", composite_poc.AUDIO_LEVEL_2)
            else audio_poc.sample_wav()
            if name in _AUDIO_EXAMPLES
            else image_poc.feedback_sample_png()
            if name == "Image feedback"
            else image_poc.sample_png()
        )
        using_sample = upload is None and name not in _TWO_INPUT_EXAMPLES
        if name in _TWO_INPUT_EXAMPLES:
            upload_b = st.file_uploader(f"{label} B", type=file_types, key=f"{name}_upload_b")
            sample_b = (
                audio_poc.mixer_sample_wav
                if name == "Audio mixer"
                else image_poc.blender_sample_png
            )
            data_b = upload_b.getvalue() if upload_b is not None else sample_b()
            st.caption(
                "Each empty upload uses its own sample. "
                + (
                    "Match WAV sample rate, length, and channels."
                    if name == "Audio mixer"
                    else "Use images with matching width and height."
                )
            )
    return name, editor_key, editor, data, data_b, using_sample


def _source_upload(
    name: str, key: str, sources: SourceFiles, target: PortAction | None = None
) -> None:
    audio = name in _AUDIO_EXAMPLES
    file_types = ["wav"] if audio else ["png", "jpg", "jpeg"]
    limit = audio_poc.MAX_UPLOAD_BYTES if audio else image_poc.MAX_UPLOAD_BYTES
    with st.form(f"{key}_add_source", clear_on_submit=True):
        upload = st.file_uploader("Upload source file", type=file_types, max_upload_size=5)
        submitted = st.form_submit_button("Add and assign file" if target else "Add source file")
    if submitted and upload is not None:
        try:
            if upload.size > limit:
                raise ValueError("Source file exceeds the 5 MiB upload limit")
            data = upload.getvalue()
            _decode(name, data)
            slot = sources.add(upload.name, data)
            if target is not None:
                sources.bind(target.node, target.port, slot)
        except _MEDIA_ERRORS as error:
            st.error(str(error))
        else:
            st.rerun()


def _source_library(name: str, key: str, sources: SourceFiles) -> None:
    with st.expander("Source files"):
        _source_upload(name, f"{key}_library", sources)
        for slot, filename in sources.names().items():
            details, remove = st.columns([3, 1])
            details.text(f"Source {slot} · {filename}")
            if remove.button(f"Remove Source {slot}", key=f"{key}_remove_source_{slot}"):
                sources.remove(slot)
                st.rerun()


def _run_context(
    editor: EditorAdapter, data: bytes, data_b: bytes, source_revision: int
) -> tuple[str, tuple[str, ...], str]:
    document = BROWSER_STORE.serialize(
        editor.graph, editor.feedback_edge_ids, registry=editor.registry
    ).decode("utf-8")
    feedback = tuple(sorted(editor.feedback_edge_ids))
    fingerprint = hashlib.sha256(
        document.encode("utf-8")
        + json.dumps(feedback).encode("utf-8")
        + hashlib.sha256(data).digest()
        + hashlib.sha256(data_b).digest()
        + str(source_revision).encode("ascii")
    ).hexdigest()
    return document, feedback, fingerprint


def _canvas_files(
    name: str, key: str, editor: EditorAdapter, data: bytes, data_b: bytes, sources: SourceFiles
) -> CanvasFileActions:
    domain = "audio" if name in _AUDIO_EXAMPLES else "image"
    source_type = f"{domain}.input"
    sources.retain_endpoints(
        {(node.node_id, "data") for node in editor.graph.nodes if node.type_id == source_type}
    )
    try:
        _, _, current = _run_context(editor, data, data_b, sources.revision)
    except ValueError:
        current = None
    run_key = f"{key}_last_run"
    if run_key in st.session_state and st.session_state[run_key] != current:
        st.session_state[run_key] = "stale"
        saved = st.session_state.get("_gallery_current_result")
        if saved is not None and saved[0] == key:
            st.session_state.pop("_gallery_current_result", None)

    def assign(event: PortAction) -> None:
        if any(
            edge.dst_node == event.node and edge.dst_port == event.port
            for edge in editor.graph.edges
        ):
            st.info("Disconnect the incoming wire to assign a file to this source.")
            return
        names = sources.names()
        current = sources.slot_for(event.node, event.port)
        endpoint = f"{key}_source_{event.node}"
        fallback = "Standalone input or sample"
        st.text(f"Assigned source · {f'Source {current}' if current else fallback}")
        with st.form(f"{endpoint}_pick_{sources.revision}"):
            slot = st.selectbox(
                "Source file",
                [None, *names],
                index=[None, *names].index(current),
                format_func=lambda letter: (
                    f"Source {letter} · {names[letter]}" if letter else fallback
                ),
            )
            apply = st.form_submit_button("Apply source")
        if apply:
            sources.bind(event.node, event.port, slot)
            st.rerun()
        _source_upload(name, endpoint, sources, event)

    def download(event: PortAction) -> None:
        try:
            _, _, fingerprint = _run_context(editor, data, data_b, sources.revision)
        except ValueError as error:
            st.error(str(error))
            return
        saved = st.session_state.get("_gallery_current_result")
        if (
            saved is None
            or saved[:2] != (key, fingerprint)
            or st.session_state.get(run_key) != fingerprint
        ):
            st.info("Run the graph to download a current result.")
            return
        value = saved[2].outputs.get(event.node, {}).get(event.port)
        if isinstance(value, audio_poc.AudioBuffer):
            encoded, filename, mime = audio_poc.encode_wav(value), "igomgo-output.wav", "audio/wav"
        elif isinstance(value, np.ndarray):
            encoded, filename, mime = image_poc.encode_png(value), "igomgo-output.png", "image/png"
        else:
            st.info("This node has no completed result. Run the graph to try again.")
            return
        st.download_button("Download result", encoded, filename, mime=mime, on_click="ignore")

    return {
        (source_type, "input", "data"): assign,
        (source_type, "output", "data"): assign,
        (f"{domain}.output", "input", "data"): download,
    }


def _setup_canvas_files(
    name: str, key: str, editor: EditorAdapter, data: bytes, data_b: bytes
) -> tuple[SourceFiles | None, CanvasFileActions | None]:
    if name not in (*_AUDIO_EXAMPLES, *_IMAGE_EXAMPLES):
        return None, None
    sources: SourceFiles = st.session_state.setdefault(
        f"{key}_sources", SourceFiles(max_total_bytes=25 * 1024 * 1024)
    )
    _source_library(name, key, sources)
    return sources, _canvas_files(name, key, editor, data, data_b, sources)


def _output(
    name: str,
    editor_key: str,
    editor: EditorAdapter,
    data: bytes,
    data_b: bytes,
    sources: SourceFiles | None,
) -> None:
    try:
        assigned = sources.assigned() if sources is not None else {}
        if name in _TWO_INPUT_EXAMPLES:
            _show_input(name, assigned.get(("input", "data"), data), source="A")
            _show_input(name, assigned.get(("input-b", "data"), data_b), source="B")
        else:
            _show_input(name, assigned.get(("input", "data"), data))
        document, feedback, fingerprint = _run_context(
            editor, data, data_b, sources.revision if sources is not None else 0
        )
        request_key = f"{editor_key}_last_run"
        run_requested = st.button("Run graph", key=f"{editor_key}_run")
        if run_requested:
            st.session_state[request_key] = fingerprint
        if request_key not in st.session_state:
            return
        if st.session_state[request_key] != fingerprint:
            st.info("Graph or input changed. Run again to refresh the output.")
            return
        with st.spinner("Processing the consumer graph..."):
            result = run_example(name, document, data, feedback, data_b, assigned)
        _show_result(name, result)
        if sources is not None:
            st.session_state["_gallery_current_result"] = (editor_key, fingerprint, result)
            request = st.session_state.get(f"{editor_key}_canvas_file")
            if run_requested and isinstance(request, PortAction):
                st.rerun()
    except (*_MEDIA_ERRORS, ExecutionError) as error:
        st.session_state.pop(f"{editor_key}_last_run", None)
        saved = st.session_state.get("_gallery_current_result")
        if saved is not None and saved[0] == editor_key:
            st.session_state.pop("_gallery_current_result", None)
        st.error(str(error))


def render_gallery(*, focus: bool) -> None:
    if focus:
        setup, draft, node, graph = st.tabs(
            ["Setup", "Canvas", "Node", "Graph"], key="focus_tab", on_change="rerun"
        )
        # Upload widgets remain mounted so Streamlit retains their files across tabs.
        with setup:
            name, editor_key, editor, data, data_b, using_sample = _setup()
            sources, actions = _setup_canvas_files(name, editor_key, editor, data, data_b)
            render_editor(editor, key=editor_key, section="setup", file_actions=actions)
        if draft.open:
            with draft:
                render_editor(editor, key=editor_key, section="canvas", file_actions=actions)
        if node.open:
            with node:
                render_editor(editor, key=editor_key, section="node")
        if graph.open:
            with graph:
                if using_sample and (sources is None or sources.slot_for("input", "data") is None):
                    st.caption("Using the generated sample. Upload a file to replace it.")
                _output(name, editor_key, editor, data, data_b, sources)
    else:
        with st.sidebar:
            name, editor_key, editor, data, data_b, using_sample = _setup()
            sources, actions = _setup_canvas_files(name, editor_key, editor, data, data_b)
        if using_sample and (sources is None or sources.slot_for("input", "data") is None):
            st.caption("Using the generated sample. Upload a file to replace it.")
        render_editor(editor, key=editor_key, file_actions=actions)
        _output(name, editor_key, editor, data, data_b, sources)
