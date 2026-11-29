import sys

import numpy as np
import pytest
from streamlit.testing.v1 import AppTest

from examples import image_poc
from igomgo_nodes.core import Executor, Graph
from igomgo_nodes.storage import BrowserFileStore
from igomgo_nodes.ui import EditorAdapter


@pytest.mark.parametrize("keep_instance", [True, False])
def test_composite_round_trip_and_image_execution(keep_instance: bool) -> None:
    graph, registry = image_poc.blender_demo()
    editor = EditorAdapter(graph, registry)
    editor.make_composite("Saved blend", keep_instance=keep_instance)
    assert len(editor.graph.nodes) == int(keep_instance)
    assert not editor.graph.edges
    (definition,) = editor.registry.composite_definitions()

    store = BrowserFileStore()
    payload = store.serialize(editor.graph, registry=editor.registry)
    restored = EditorAdapter(Graph(), registry)
    document = store.deserialize(payload, registry)
    assert not registry.composite_definitions()
    restored.replace_graph(document.graph, composites=document.composites)
    if not keep_instance:
        restored.add_node(definition.type_id)

    (node,) = restored.graph.nodes
    spec = restored.registry.resolve(node.type_id).spec
    assert {port.name for port in spec.inputs} == {"input.data", "input-b.data"}
    assert {port.name for port in spec.outputs} == {"output.data"}
    black = np.zeros((2, 2, 3), dtype=np.uint8)
    white = np.full_like(black, 255)
    flat = Executor().run(
        graph, registry, inputs={"input": {"data": black}, "input-b": {"data": white}}
    )
    bundled = Executor().run(
        restored.graph,
        restored.registry,
        inputs={node.node_id: {"input.data": black, "input-b.data": white}},
    )
    np.testing.assert_array_equal(
        bundled.outputs[node.node_id]["output.data"], flat.outputs["output"]["data"]
    )


def test_work_from_canvas_panels_and_invalid_graph(monkeypatch: pytest.MonkeyPatch) -> None:
    # AppTest installs its script as __main__; restore it for spawned worker tests.
    monkeypatch.setitem(sys.modules, "__main__", sys.modules["__main__"])

    def app() -> None:
        import streamlit as st

        from examples.image_poc import blender_demo
        from igomgo_nodes.ui import EditorAdapter, render_editor

        if "adapter" not in st.session_state:
            graph, registry = blender_demo()
            editor = EditorAdapter(graph, registry)
            editor.select_node("blender")
            st.session_state.adapter = editor
        render_editor(st.session_state.adapter, section="canvas", file_actions={})

    at = AppTest.from_function(app).run()
    assert not at.exception
    editor = at.session_state["adapter"]
    original = editor.graph
    at.button(key="editor_canvas_add").click().run()
    at.button(key="editor_cancel_canvas_panel").click().run()
    assert editor.graph == original
    at.button(key="editor_composite_InUse").click().run()
    assert any(item.label == "Composite name" for item in at.text_input)
    at.button(key="editor_cancel_canvas_panel").click().run()
    assert editor.graph == original
    assert not editor.registry.composite_definitions()
    at.button(key="editor_Analyze Node").click().run()
    assert any("valid" in item.value for item in at.success)
    at.button(key="editor_Edit Node").click().run()
    parameter = next(item for item in at.text_input if item.label.lower() == "blend")
    parameter.set_value("0.25")
    next(item for item in at.button if item.label == "Apply parameters").click().run()
    assert editor.node("blender").params["blend"] == 0.25
    at.button(key="editor_clone").click().run()
    assert editor.selected_id is not None
    clone = editor.node(editor.selected_id)
    assert clone.params == editor.node("blender").params
    assert editor.graph.edges == original.edges
    for mode in ("Archive", "InUse"):
        at.button(key=f"editor_composite_{mode}").click().run()
        assert any("Fix the graph" in item.value for item in at.error)
        assert all(item.label != "Composite name" for item in at.text_input)
    at.button(key="editor_clear_canvas").click().run()
    assert not editor.graph.nodes
    assert editor.selected_id is None
    at.button(key="editor_canvas_add").click().run()
    at.selectbox(key="editor_canvas_node_type").select("image.blender").run()
    (added,) = editor.graph.nodes
    assert added.type_id == "image.blender"
    assert editor.selected_id == added.node_id
    assert not at.exception


def test_composite_preserves_feedback_output() -> None:
    graph, registry = image_poc.feedback_demo()
    editor = EditorAdapter(graph, registry)
    edge_ids = frozenset(edge.edge_id for edge in graph.edges if edge.src_node == edge.dst_node)
    editor.set_feedback_edges(edge_ids)
    editor.make_composite("Feedback blur", keep_instance=True)
    (node,) = editor.graph.nodes
    sample = np.zeros((8, 8, 3), dtype=np.uint8)
    sample[4, 4] = 255
    flat = Executor().run(
        graph, registry, feedback_edge_ids=edge_ids, inputs={"input": {"data": sample}}
    )
    bundled = Executor().run(
        editor.graph, editor.registry, inputs={node.node_id: {"input.data": sample}}
    )
    np.testing.assert_array_equal(
        bundled.outputs[node.node_id]["output.data"], flat.outputs["output"]["data"]
    )


def test_nested_composite_modal_saves_and_discards(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(sys.modules, "__main__", sys.modules["__main__"])

    def app() -> None:
        import streamlit as st

        from examples.image_poc import blender_demo
        from igomgo_nodes.ui import EditorAdapter, render_editor

        if "adapter" not in st.session_state:
            graph, registry = blender_demo()
            editor = EditorAdapter(graph, registry)
            editor.make_composite("Inner blend", keep_instance=True)
            editor.make_composite("Outer blend", keep_instance=True)
            st.session_state.adapter = editor
        render_editor(st.session_state.adapter, section="canvas", file_actions={})

    at = AppTest.from_function(app).run()
    editor = at.session_state["adapter"]
    original = editor.registry.composite_definitions()
    outer_graph = editor.graph
    inner, outer = original

    def click(label: str) -> None:
        next(item for item in at.button if item.label == label).click().run()
        assert not at.exception

    def edit_nested() -> None:
        at.button(key="editor_edit_composite").click().run()
        next(item for item in at.selectbox if item.label == "Selected node").select(
            outer.graph.nodes[0].node_id
        ).run()
        next(
            item
            for item in at.button
            if item.label == "Edit Composite Node" and item.key != "editor_edit_composite"
        ).click().run()
        next(item for item in at.selectbox if item.label == "Selected node").select("blender").run()
        next(
            item
            for item in at.button
            if item.label == "Edit Node" and item.key != "editor_Edit Node"
        ).click().run()
        next(item for item in at.text_input if item.label.lower() == "blend").set_value("0.5")
        next(
            item
            for item in at.button
            if item.label == "Apply parameters" and "_canvas_edit_" in (item.key or "")
        ).click().run()
        click("Save to parent")

    edit_nested()
    assert editor.registry.composite_definitions() == original
    click("Cancel")
    assert editor.registry.composite_definitions() == original

    edit_nested()
    click("Save composite")
    assert editor.graph == outer_graph
    store = BrowserFileStore()
    payload = store.serialize(editor.graph, registry=editor.registry)
    _, fresh_registry = image_poc.blender_demo()
    document = store.deserialize(payload, fresh_registry)
    updated = fresh_registry.with_composites(document.composites).composite(inner.type_id)
    assert updated is not None
    assert next(node for node in updated.graph.nodes if node.node_id == "blender").params == {
        "blend": 0.5
    }


def test_composite_edit_rejects_recursive_definition() -> None:
    graph, registry = image_poc.blender_demo()
    editor = EditorAdapter(graph, registry)
    editor.make_composite("Blend", keep_instance=True)
    (original,) = editor.registry.composite_definitions()
    draft = editor.open_composite(original.type_id)
    draft.add_node(original.type_id)
    with pytest.raises(ValueError, match="cannot contain themselves"):
        editor.save_composite(original.type_id, draft)
    assert editor.registry.composite_definitions() == (original,)


def test_composite_edit_preserves_wires_when_ports_become_incompatible() -> None:
    graph, registry = image_poc.blender_demo()
    editor = EditorAdapter(graph, registry)
    editor.make_composite("Blend", keep_instance=True)
    (instance,) = editor.graph.nodes
    editor.add_node("image.output")
    assert editor.selected_id is not None
    editor.connect(instance.node_id, "output.data", editor.selected_id, "data")
    original = editor.registry
    outer_graph = editor.graph

    draft = editor.open_composite(instance.type_id)
    draft.remove_node("output")
    with pytest.raises(ValueError, match="output.data"):
        editor.save_composite(instance.type_id, draft)
    assert editor.graph == outer_graph
    assert editor.registry is original
