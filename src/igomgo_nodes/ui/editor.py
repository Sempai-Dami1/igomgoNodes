"""Reusable Streamlit controls around the graph editor adapter."""

import json
from collections.abc import Callable, Mapping
from typing import Literal

import streamlit as st

from igomgo_nodes.core import BaseNode, GraphPolicy, LoopPolicy, Position

from .adapter import EditorAdapter
from .canvas import PortAction, render_canvas

CanvasFileRenderer = Callable[[PortAction], None]
CanvasFileActions = Mapping[tuple[str, Literal["input", "output"], str], CanvasFileRenderer]


def _file_switch(key: str) -> None:
    st.toggle("Work From Canvas", value=True, key=f"{key}_work_from_canvas")
    if not st.session_state[f"{key}_work_from_canvas"]:
        st.session_state.pop(f"{key}_canvas_file", None)


def _action(editor: EditorAdapter, operation: Callable[[], None], message: str) -> None:
    try:
        operation()
    except (ValueError, KeyError) as error:
        editor.notice = ("error", str(error))
        st.rerun()
    else:
        editor.notice = ("success", message)
        st.rerun()


def _parameter_fields(
    node_type: type[BaseNode], values: Mapping[str, object], key: str
) -> tuple[dict[str, object], set[str]]:
    model = node_type.parameter_model
    if model is None:
        return {
            "": st.text_area(
                "Parameters (JSON object)", json.dumps(dict(values), indent=2), key=f"{key}_json"
            )
        }, {""}
    schema = model.model_json_schema()
    properties = schema.get("properties", {})
    fields: dict[str, object] = {}
    json_fields: set[str] = set()
    for name, spec in properties.items():
        label = spec.get("title", name)
        value = values.get(name, spec.get("default"))
        widget_key = f"{key}_{name}"
        help_text = spec.get("description")
        kind = spec.get("type")
        if "enum" in spec:
            choices = spec["enum"]
            fields[name] = st.selectbox(
                label,
                choices,
                index=choices.index(value) if value in choices else 0,
                key=widget_key,
                help=help_text,
            )
        elif kind == "boolean":
            fields[name] = st.checkbox(label, value=bool(value), key=widget_key, help=help_text)
        elif kind in ("integer", "number"):
            # Text preserves exact integers and lets Pydantic report constraints on submit.
            fields[name] = st.text_input(
                label, value="" if value is None else str(value), key=widget_key, help=help_text
            )
            json_fields.add(name)
        elif kind == "string":
            fields[name] = st.text_input(
                label, value="" if value is None else str(value), key=widget_key, help=help_text
            )
        else:
            fields[name] = st.text_area(
                f"{label} (JSON)", json.dumps(value, indent=2), key=widget_key, help=help_text
            )
            json_fields.add(name)
    return fields, json_fields


def _parse_parameters(fields: dict[str, object], json_fields: set[str]) -> dict[str, object]:
    result = dict(fields)
    for name in json_fields:
        value = fields[name]
        if not isinstance(value, str):
            raise ValueError(f"JSON field {name} must be text")
        result[name] = json.loads(value)
    if "" in json_fields:
        whole = result[""]
        if not isinstance(whole, dict):
            raise ValueError("Parameters must be a JSON object")
        return whole
    return result


def _palette(editor: EditorAdapter, key: str) -> None:
    st.subheader("Node palette")
    types = {node_type.spec.type_id: node_type for node_type in editor.registry.node_types()}
    if not types:
        st.info("Register consumer node types to populate the palette.")
        return
    type_id = st.selectbox(
        "Node type",
        tuple(types),
        key=f"{key}_palette",
        format_func=lambda value: f"{types[value].spec.category} / {types[value].spec.title}",
    )
    with st.form(f"{key}_add_{type_id}"):
        fields, json_fields = _parameter_fields(types[type_id], {}, f"{key}_new_{type_id}")
        if st.form_submit_button("Add node"):
            _action(
                editor,
                lambda: editor.add_node(type_id, _parse_parameters(fields, json_fields)),
                "Node added.",
            )


def _policy(editor: EditorAdapter, key: str) -> None:
    st.subheader("Graph policy")
    policy = editor.graph.policy
    loop = policy.loop
    with st.form(f"{key}_policy_{editor.revision}"):
        allowed = st.checkbox("Allow graph feedback", value=policy.allow_feedback)
        iterations = st.number_input(
            "Maximum iterations",
            min_value=1,
            help="Default and upper limit for individual feedback loops.",
            value=loop.max_iterations if loop else 3,
            step=1,
        )
        timeout = st.number_input(
            "Timeout (seconds)",
            min_value=0.0,
            value=loop.timeout_seconds if loop else 10.0,
        )
        capture = st.number_input(
            "Capture every N iterations",
            min_value=1,
            value=loop.capture_every if loop else 1,
            step=1,
        )
        if st.form_submit_button("Apply policy"):

            def apply() -> None:
                editor.set_policy(
                    GraphPolicy(
                        allow_feedback=allowed,
                        loop=LoopPolicy(
                            max_iterations=int(iterations),
                            timeout_seconds=float(timeout),
                            capture_every=int(capture),
                        )
                        if allowed
                        else None,
                    )
                )

            _action(editor, apply, "Graph policy updated.")
    st.caption("Feedback is one graph-wide permission. Runs are always a finite virtual spiral.")


def _inspector(editor: EditorAdapter, key: str) -> None:
    st.subheader("Inspector")
    ids = [node.node_id for node in editor.graph.nodes]
    if not ids:
        st.info("Add a node to begin.")
        return
    initial = ids.index(editor.selected_id) if editor.selected_id in ids else None
    selected = st.selectbox(
        "Selected node",
        ids,
        index=initial,
        placeholder="Tap a node or choose here",
        format_func=lambda value: (
            f"{editor.registry.resolve(editor.node(value).type_id).spec.title} ({value[:8]})"
        ),
        key=f"{key}_selection_{editor.selected_id}",
    )
    if selected != editor.selected_id and selected is not None:
        editor.select_node(selected)
        st.rerun()
    if selected is None:
        return
    node = editor.node(selected)
    node_type = editor.registry.resolve(node.type_id)
    st.caption(f"Type: {node.type_id} | ID: {node.node_id}")
    st.write("Inputs", [port.model_dump() for port in node_type.spec.inputs])
    st.write("Outputs", [port.model_dump() for port in node_type.spec.outputs])
    limit = node_type.input_connection_limit(node_type.validate_params(node.params))
    if limit is not None:
        st.caption(f"Maximum incoming connections: {limit} (including direct loopbacks)")
    with st.form(f"{key}_params_{node.node_id}_{editor.revision}"):
        fields, json_fields = _parameter_fields(
            node_type, node.params, f"{key}_param_{node.node_id}_{editor.revision}"
        )
        if st.form_submit_button("Apply parameters"):
            _action(
                editor,
                lambda: editor.update_params(node.node_id, _parse_parameters(fields, json_fields)),
                "Parameters updated.",
            )
    direct_edges = [
        edge
        for edge in editor.graph.edges
        if edge.src_node == node.node_id and edge.dst_node == node.node_id
    ]
    if direct_edges and editor.graph.policy.allow_feedback:
        edge_ids = {edge.edge_id for edge in direct_edges}
        with st.form(f"{key}_direct_loopbacks_{node.node_id}_{editor.revision}"):
            chosen = st.multiselect(
                "Active direct loopbacks",
                [edge.edge_id for edge in direct_edges],
                default=sorted(editor.feedback_edge_ids & edge_ids),
                format_func=lambda edge_id: next(
                    f"{edge.src_port} -> {edge.dst_port} ({edge.edge_id[:8]})"
                    for edge in direct_edges
                    if edge.edge_id == edge_id
                ),
                help="A selected connection feeds the next graph iteration.",
            )
            if st.form_submit_button("Apply direct loopbacks"):
                _action(
                    editor,
                    lambda: editor.set_feedback_edges(
                        (editor.feedback_edge_ids - edge_ids) | frozenset(chosen)
                    ),
                    "Direct loopbacks validated.",
                )
    loop = editor.graph.policy.loop
    active = loop is not None and editor.has_independent_loopback(node.node_id)
    if active or node.feedback_max_iterations is not None:
        with st.form(f"{key}_loop_iterations_{node.node_id}_{editor.revision}"):
            inherit = st.checkbox(
                "Use graph default",
                value=node.feedback_max_iterations is None or not active,
                disabled=not active,
            )
            count = st.number_input(
                "Loop maximum iterations",
                min_value=1,
                max_value=loop.max_iterations if loop else None,
                value=node.feedback_max_iterations or (loop.max_iterations if loop else 1),
                step=1,
                disabled=not active,
            )
            if not active:
                st.caption("The saved override can be cleared while this loop is inactive.")
            if st.form_submit_button("Apply loop iterations"):
                _action(
                    editor,
                    lambda: editor.set_feedback_max_iterations(
                        node.node_id, None if inherit else int(count)
                    ),
                    "Loop iterations updated.",
                )
    st.caption("Touch: select a node, then use coordinates or the move buttons.")
    with st.form(
        f"{key}_move_{node.node_id}_{editor.revision}_{node.position.x}_{node.position.y}"
    ):
        x = st.number_input("X", value=node.position.x)
        y = st.number_input("Y", value=node.position.y)
        if st.form_submit_button("Move to position"):
            _action(
                editor,
                lambda: editor.move_node(node.node_id, Position(x=x, y=y)),
                "Position updated.",
            )
    for column, (label, dx, dy) in zip(
        st.columns(4),
        (("Left", -40, 0), ("Right", 40, 0), ("Up", 0, -40), ("Down", 0, 40)),
        strict=True,
    ):
        if column.button(label, key=f"{key}_move_{label}"):
            _action(
                editor,
                lambda dx=dx, dy=dy: editor.move_node(
                    node.node_id, Position(x=node.position.x + dx, y=node.position.y + dy)
                ),
                "Position updated.",
            )
    if st.button("Delete selected node", key=f"{key}_delete"):
        _action(
            editor, lambda: editor.remove_node(node.node_id), "Node and attached edges deleted."
        )


def _connections(editor: EditorAdapter, key: str) -> None:
    st.subheader("Connections")
    st.caption("Connect named ports here or drag between their bubbles on the canvas.")
    sources = [
        node.node_id
        for node in editor.graph.nodes
        if editor.registry.resolve(node.type_id).spec.outputs
    ]
    targets = [
        node.node_id
        for node in editor.graph.nodes
        if editor.registry.resolve(node.type_id).spec.inputs
    ]

    def node_label(node_id: str) -> str:
        return f"{editor.registry.resolve(editor.node(node_id).type_id).spec.title} ({node_id[:8]})"

    if sources and targets:
        src = st.selectbox("Source node", sources, format_func=node_label, key=f"{key}_src")
        dst = st.selectbox("Target node", targets, format_func=node_label, key=f"{key}_dst")
        src_ports = editor.registry.resolve(editor.node(src).type_id).spec.outputs
        dst_ports = editor.registry.resolve(editor.node(dst).type_id).spec.inputs
        with st.form(f"{key}_connect_{src}_{dst}"):
            src_port = st.selectbox("Output port", [port.name for port in src_ports])
            dst_port = st.selectbox("Input port", [port.name for port in dst_ports])
            if st.form_submit_button("Connect"):
                _action(
                    editor,
                    lambda: editor.connect(src, src_port, dst, dst_port),
                    "Connection added.",
                )
    else:
        st.info("Add nodes with inputs and outputs to connect them.")
    edges = {edge.edge_id: edge for edge in editor.graph.edges}
    if not edges:
        return

    def edge_label(edge_id: str) -> str:
        edge = edges[edge_id]
        return (
            f"{node_label(edge.src_node)}.{edge.src_port} -> "
            f"{node_label(edge.dst_node)}.{edge.dst_port}"
        )

    selected_edge_id = editor.selected_edge_id
    if selected_edge_id is not None:
        st.caption(f"Selected connection: {edge_label(selected_edge_id)}")
        if st.button("Delete selected connection", key=f"{key}_delete_edge"):
            _action(
                editor,
                lambda: editor.disconnect(selected_edge_id),
                "Connection removed.",
            )
    edge_id = st.selectbox(
        "Connection", tuple(edges), format_func=edge_label, key=f"{key}_edge_{editor.revision}"
    )
    if st.button("Disconnect", key=f"{key}_disconnect"):
        _action(editor, lambda: editor.disconnect(edge_id), "Connection removed.")
    if editor.graph.policy.allow_feedback:
        with st.form(f"{key}_feedback_{editor.revision}"):
            feedback = st.multiselect(
                "Next-iteration feedback connections",
                tuple(edges),
                default=sorted(editor.feedback_edge_ids),
                format_func=edge_label,
            )
            if st.form_submit_button("Apply feedback boundaries"):
                _action(
                    editor,
                    lambda: editor.set_feedback_edges(frozenset(feedback)),
                    "Feedback boundaries validated.",
                )


def _canvas(
    editor: EditorAdapter,
    key: str,
    *,
    selection_controls: bool = False,
    file_actions: CanvasFileActions | None = None,
) -> None:
    notice = st.empty()
    if selection_controls:
        st.caption("Select a node or connection, then use the matching delete button below.")
    else:
        st.caption("Select a node or connection to inspect it.")
    st.caption(
        "Drag an output bubble to an input. To add another connection, Ctrl+click "
        "the output and click the input, or tap the two bubbles on a phone."
    )
    renderers: dict[tuple[str, str, str], CanvasFileRenderer] = {}
    if file_actions and st.session_state.get(f"{key}_work_from_canvas", True):
        for node in editor.graph.nodes:
            spec = editor.registry.resolve(node.type_id).spec
            for (type_id, direction, port), renderer in file_actions.items():
                named_ports = spec.inputs if direction == "input" else spec.outputs
                if type_id == node.type_id and any(item.name == port for item in named_ports):
                    renderers[node.node_id, direction, port] = renderer
    if renderers:
        st.caption(
            "Select a highlighted port for file actions. On touch, use Connect to start a wire."
        )
    request_key = f"{key}_canvas_file"

    def open_file(event: PortAction) -> None:
        st.session_state[request_key] = event

    render_canvas(
        editor,
        f"{key}_canvas",
        file_actions=dict.fromkeys(renderers, "Open file actions"),
        on_file=open_file,
    )
    request = st.session_state.get(request_key)
    if isinstance(request, PortAction):
        renderer = renderers.get((request.node, request.direction, request.port))
        if renderer is None:
            st.session_state.pop(request_key, None)
        else:
            with st.container(border=True):
                st.text(f"{request.node} · {request.port}")
                if st.button("Close file actions", key=f"{key}_close_canvas_file"):
                    st.session_state.pop(request_key, None)
                    st.rerun()
                renderer(request)
    if editor.notice is not None:
        level, message = editor.notice
        if level == "error":
            notice.error(message)
        else:
            notice.success(message)
    if selection_controls:
        selected_node_id = editor.selected_id
        selected_edge_id = editor.selected_edge_id
        node_button, connection_button = st.columns(2)
        with node_button:
            if (
                st.button(
                    "Delete Selected Node",
                    key=f"{key}_canvas_delete_node",
                    disabled=selected_node_id is None,
                )
                and selected_node_id is not None
            ):
                _action(
                    editor,
                    lambda: editor.remove_node(selected_node_id),
                    "Node and attached edges deleted.",
                )
        with connection_button:
            if (
                st.button(
                    "Delete Selected Connection",
                    key=f"{key}_canvas_delete_connection",
                    disabled=selected_edge_id is None,
                )
                and selected_edge_id is not None
            ):
                _action(
                    editor,
                    lambda: editor.disconnect(selected_edge_id),
                    "Connection removed.",
                )


def _node_controls(editor: EditorAdapter, key: str, *, stacked: bool = False) -> None:
    if stacked:
        _inspector(editor, key)
        _connections(editor, key)
    else:
        inspector, connections = st.columns(2)
        with inspector:
            _inspector(editor, key)
        with connections:
            _connections(editor, key)


def _validation(editor: EditorAdapter, key: str) -> None:
    st.caption(f"{len(editor.graph.nodes)} nodes | {len(editor.graph.edges)} connections")
    if st.button("Validate graph", key=f"{key}_validate"):
        try:
            editor.graph.validate_connections(editor.registry)
            editor.graph.validate_feedback()
            editor.graph.unroll(feedback_edge_ids=editor.feedback_edge_ids)
            for node in editor.graph.nodes:
                editor.registry.resolve(node.type_id).validate_params(node.params)
        except (ValueError, KeyError) as error:
            st.error(str(error))
        else:
            st.success("Graph is valid, including feedback boundaries. No processing was run.")


def _notice(editor: EditorAdapter) -> None:
    if editor.notice is not None:
        level, message = editor.notice
        if level == "error":
            st.error(message)
        else:
            st.success(message)


def render_editor(
    editor: EditorAdapter,
    *,
    key: str = "editor",
    section: Literal["all", "setup", "canvas", "node"] = "all",
    file_actions: CanvasFileActions | None = None,
) -> None:
    """Render editor controls and optional file panels keyed by type ID, direction, and port."""
    if section == "all":
        with st.sidebar:
            _palette(editor, key)
            _policy(editor, key)
            if file_actions:
                _file_switch(key)
        _canvas(editor, key, file_actions=file_actions)
        _node_controls(editor, key)
        _validation(editor, key)
    elif section == "setup":
        _palette(editor, key)
        _policy(editor, key)
        if file_actions:
            _file_switch(key)
        _notice(editor)
    elif section == "canvas":
        _canvas(editor, key, selection_controls=True, file_actions=file_actions)
        _validation(editor, key)
    elif section == "node":
        _notice(editor)
        _node_controls(editor, key, stacked=True)
    else:
        raise ValueError(f"Unknown editor section: {section}")
