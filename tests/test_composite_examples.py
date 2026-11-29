import numpy as np
import pytest

from examples import audio_poc, composite_poc, image_poc
from examples.gallery import _run_context, example_graph, restore_example, run_example
from igomgo_nodes.ui import EditorAdapter


@pytest.mark.parametrize(
    "name",
    (*composite_poc.AUDIO_EXAMPLES, *composite_poc.IMAGE_EXAMPLES),
)
def test_runnable_composite_example(name: str) -> None:
    graph, registry = example_graph(name)
    editor = EditorAdapter(graph, registry)
    audio = name in composite_poc.AUDIO_EXAMPLES
    data = audio_poc.feedback_sample_wav() if audio else image_poc.sample_png()
    document, feedback, _ = _run_context(editor, data, b"", 0)
    restored = restore_example(name, document.encode())
    assert restored.graph == graph
    assert restored.registry.composite_definitions() == registry.composite_definitions()

    result = run_example(name, document, data, feedback)
    assert not result.timed_out
    output = result.outputs["output"]["data"]
    if audio:
        assert isinstance(output, audio_poc.AudioBuffer)
        source = audio_poc.decode_wav(data)
        assert output.samples.shape == source.samples.shape
        assert output.sample_rate == source.sample_rate
        if name == composite_poc.AUDIO_LEVEL_2:
            assert np.max(np.abs(output.samples[4000:5600])) > 0.05
    else:
        assert isinstance(output, np.ndarray)
        source = image_poc.decode_image(data)
        assert output.shape == source.shape
        grayscale = np.array_equal(output[:, :, 0], output[:, :, 1])
        assert grayscale == (name == composite_poc.IMAGE_LEVEL_1)


def test_nested_edit_invalidates_run_and_survives_gallery_restore() -> None:
    name = composite_poc.IMAGE_LEVEL_2
    graph, registry = example_graph(name)
    editor = EditorAdapter(graph, registry)
    data = image_poc.sample_png()
    document, feedback, fingerprint = _run_context(editor, data, b"", 0)

    outer_type = editor.node("composite").type_id
    outer = editor.open_composite(outer_type)
    inner_type = outer.node("soft").type_id
    inner = outer.open_composite(inner_type)
    inner.update_params("blur", {"radius": 9})
    outer.save_composite(inner_type, inner)
    editor.save_composite(outer_type, outer)
    updated, _, current = _run_context(editor, data, b"", 0)

    assert editor.graph == graph
    assert current != fingerprint
    restored = restore_example(name, updated.encode())
    assert restored.open_composite(inner_type).node("blur").params == {"radius": 9}
    previous_output = run_example(name, document, data, feedback).outputs["output"]["data"]
    updated_output = run_example(name, updated, data, feedback).outputs["output"]["data"]
    assert not np.array_equal(previous_output, updated_output)
