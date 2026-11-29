import pytest

from examples import image_poc
from igomgo_nodes.ui import EditorAdapter, PortAction, SourceFiles
from igomgo_nodes.ui.canvas import apply_canvas_event


def test_shared_source_removal_clears_bindings_before_slot_reuse() -> None:
    sources = SourceFiles(max_total_bytes=20)
    assert sources.add("first.png", b"first") == "A"
    assert sources.add("second.png", b"second") == "B"
    sources.bind("input", "data", "A")
    sources.bind("input-b", "data", "A")
    revision = sources.revision
    sources.remove("A")
    assert sources.revision > revision
    assert sources.assigned() == {}
    assert sources.names() == {"B": "second.png"}
    assert sources.add("third.png", b"third") == "A"
    assert sources.assigned() == {}
    sources.bind("input-b", "data", "B")
    assert sources.assigned() == {("input-b", "data"): b"second"}


def test_source_slot_count_and_byte_limits_leave_existing_files_intact() -> None:
    sources = SourceFiles(max_total_bytes=26)
    with pytest.raises(ValueError, match="total size"):
        sources.add("oversized.png", b"x" * 27)
    for index in range(26):
        sources.add(f"{index}.png", b"x")
    assert sources.names()["Z"] == "25.png"
    with pytest.raises(ValueError, match="26 sources"):
        sources.add("extra.png", b"x")
    assert len(sources.names()) == 26


def test_canvas_file_event_is_opt_in_and_reports_exact_endpoint() -> None:
    graph, registry = image_poc.blender_demo()
    editor = EditorAdapter(graph, registry)
    actions = {("input-b", "output", "data"): "Choose source file"}
    events: list[PortAction] = []
    raw = {"kind": "file", "node": "input-b", "direction": "output", "port": "data"}
    with pytest.raises(ValueError, match="unavailable"):
        apply_canvas_event(editor, raw)
    with pytest.raises(ValueError, match="unavailable"):
        apply_canvas_event(
            editor, {**raw, "node": "input"}, file_actions=actions, on_file=events.append
        )
    apply_canvas_event(editor, raw, file_actions=actions, on_file=events.append)
    assert events == [PortAction.model_validate(raw)]
    assert editor.graph == graph
