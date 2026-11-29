"""Named-port canvas backed by transactional editor actions."""

from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, Field, TypeAdapter
from streamlit import session_state
from streamlit.components.v2 import component

from igomgo_nodes.core import Position

from .adapter import EditorAdapter


class Connect(BaseModel):
    kind: Literal["connect"]
    source: str
    output: str
    target: str
    input: str


class Move(BaseModel):
    kind: Literal["move"]
    node: str
    position: Position


class Select(BaseModel):
    kind: Literal["node", "edge"]
    id: str


class PortAction(BaseModel):
    kind: Literal["file"]
    node: str
    direction: Literal["input", "output"]
    port: str


_EVENT = TypeAdapter(Annotated[Connect | Move | Select | PortAction, Field(discriminator="kind")])
_ASSETS = Path(__file__).parent
_component = component(
    "igomgo_named_port_canvas",
    html="""
    <div class="viewport" aria-label="Graph canvas"><div class="scene"></div></div>
    <div class="view-controls" aria-label="Canvas zoom">
      <button type="button" data-zoom="out" aria-label="Zoom out">&minus;</button>
      <button type="button" data-zoom="in" aria-label="Zoom in">+</button>
      <button type="button" data-zoom="fit">Fit graph</button>
    </div>
    """,
    css=(_ASSETS / "canvas.css").read_text(encoding="utf-8"),
    js=(_ASSETS / "canvas.js").read_text(encoding="utf-8"),
)


def apply_canvas_event(
    editor: EditorAdapter,
    raw: object,
    *,
    file_actions: Mapping[tuple[str, str, str], str] | None = None,
    on_file: Callable[[PortAction], None] | None = None,
) -> None:
    event = _EVENT.validate_python(raw)
    if isinstance(event, Connect):
        editor.connect(event.source, event.output, event.target, event.input)
        editor.select_node(event.source)
    elif isinstance(event, Move):
        editor.move_node(event.node, event.position)
    elif isinstance(event, PortAction):
        if (
            on_file is None
            or file_actions is None
            or (event.node, event.direction, event.port) not in file_actions
        ):
            raise ValueError("File action is unavailable for this port")
        on_file(event)
    elif event.kind == "node":
        editor.select_node(event.id)
    else:
        if not any(edge.edge_id == event.id for edge in editor.graph.edges):
            raise ValueError("Unknown connection")
        editor.selected_id = None
        editor.selected_edge_id = event.id
        editor.refresh_canvas()


def render_canvas(
    editor: EditorAdapter,
    key: str,
    *,
    file_actions: Mapping[tuple[str, str, str], str] | None = None,
    on_file: Callable[[PortAction], None] | None = None,
) -> None:
    def on_action() -> None:
        try:
            apply_canvas_event(
                editor, session_state[key]["action"], file_actions=file_actions, on_file=on_file
            )
        except (ValueError, KeyError) as error:
            editor.notice = ("error", str(error))
        else:
            editor.notice = None

    files_by_node: dict[str, list[dict[str, str]]] = {}
    for (node_id, direction, port), label in (file_actions or {}).items():
        files_by_node.setdefault(node_id, []).append(
            {"direction": direction, "port": port, "label": label}
        )
    nodes = []
    visuals = {node.id: node for node in editor.flow_state.nodes}
    for node in editor.graph.nodes:
        visual = visuals[node.node_id]
        spec = editor.registry.resolve(node.type_id).spec
        background = visual.style.get("backgroundImage")
        nodes.append(
            {
                "id": node.node_id,
                "x": node.position.x,
                "y": node.position.y,
                "title": spec.title,
                "icon": "" if background else spec.icon,
                "background": background,
                "inputs": [port.name for port in spec.inputs],
                "outputs": [port.name for port in spec.outputs],
                "files": files_by_node.get(node.node_id, []),
                "selected": node.node_id == editor.selected_id,
            }
        )
    _component(
        key=key,
        data={
            "nodes": nodes,
            "edges": [
                {
                    **edge.model_dump(),
                    "selected": edge.edge_id == editor.selected_edge_id,
                    "feedback": edge.edge_id in editor.feedback_edge_ids,
                }
                for edge in editor.graph.edges
            ],
        },
        on_action_change=on_action,
    )
