"""Small runnable examples for editing composites one and two levels deep."""

from igomgo_nodes.core import CompositeDefinition, Edge, Graph, NodeInstance, NodeRegistry, Position

from . import audio_poc, image_poc
from .common import chain

AUDIO_LEVEL_1 = "Audio composite Level 1"
AUDIO_LEVEL_2 = "Audio composite Level 2"
IMAGE_LEVEL_1 = "Image composite Level 1"
IMAGE_LEVEL_2 = "Image composite Level 2"
AUDIO_EXAMPLES = (AUDIO_LEVEL_1, AUDIO_LEVEL_2)
IMAGE_EXAMPLES = (IMAGE_LEVEL_1, IMAGE_LEVEL_2)


class BlendSource(image_poc.ImageInput):
    spec = image_poc.ImageInput.spec.model_copy(
        update={
            "type_id": "image.blend_source",
            "outputs": (
                image_poc.ImageInput.spec.outputs[0].model_copy(update={"max_connections": 2}),
            ),
        }
    )


def _wire(source: str, target: str, output: str = "data", input_port: str = "data") -> Edge:
    return Edge(
        edge_id=f"{source}-{target}-{input_port}",
        src_node=source,
        src_port=output,
        dst_node=target,
        dst_port=input_port,
    )


def _node(node_id: str, type_id: str, x: int, y: int = 0) -> NodeInstance:
    return NodeInstance(node_id=node_id, type_id=type_id, position=Position(x=x, y=y))


def _wrap(domain: str, definition: CompositeDefinition, input_port: str = "input.data") -> Graph:
    return Graph(
        nodes=(
            _node("input", f"{domain}.input", 0),
            _node("composite", definition.type_id, 220),
            _node("output", f"{domain}.output", 520),
        ),
        edges=(
            _wire("input", "composite", input_port=input_port),
            _wire("composite", "output", output="output.data"),
        ),
    )


def audio(name: str, *, include_composites: bool) -> tuple[Graph, NodeRegistry]:
    level_one, _ = chain(
        (audio_poc.AudioInput, audio_poc.Gain, audio_poc.LowPass, audio_poc.AudioOutput)
    )
    _, registry = audio_poc.demo()
    inner = CompositeDefinition(
        type_id="composite.demo.tone_shaper", title="Tone Shaper", graph=level_one
    )
    outer = CompositeDefinition(
        type_id="composite.demo.filtered_echo",
        title="Filtered Echo",
        graph=Graph(
            nodes=(
                _node("input", "audio.input", 0),
                _node("tone", inner.type_id, 220),
                NodeInstance(
                    node_id="delay",
                    type_id="audio.delay",
                    params={"delay_samples": 4000, "feedback": 0.45},
                    position=Position(x=500),
                ),
                _node("output", "audio.output", 720),
            ),
            edges=(
                _wire("input", "tone", input_port="input.data"),
                _wire("tone", "delay", output="output.data"),
                _wire("delay", "output"),
            ),
        ),
    )
    if include_composites:
        registry.register_composite(inner)
        if name == AUDIO_LEVEL_2:
            registry.register_composite(outer)
    return _wrap("audio", outer if name == AUDIO_LEVEL_2 else inner), registry


def image(name: str, *, include_composites: bool) -> tuple[Graph, NodeRegistry]:
    level_one, _ = chain(
        (image_poc.ImageInput, image_poc.Grayscale, image_poc.Blur, image_poc.ImageOutput)
    )
    _, registry = image_poc.blender_demo()
    registry.register(BlendSource)
    inner = CompositeDefinition(
        type_id="composite.demo.soft_monochrome", title="Soft Monochrome", graph=level_one
    )
    outer = CompositeDefinition(
        type_id="composite.demo.soft_monochrome_blend",
        title="Soft Monochrome Blend",
        graph=Graph(
            nodes=(
                _node("blend_source", BlendSource.spec.type_id, 0, 90),
                _node("soft", inner.type_id, 220, 180),
                _node("blend", "image.blender", 500, 90),
                _node("output", "image.output", 720, 90),
            ),
            edges=(
                _wire("blend_source", "soft", input_port="input.data"),
                _wire("blend_source", "blend", input_port="a"),
                _wire("soft", "blend", output="output.data", input_port="b"),
                _wire("blend", "output"),
            ),
        ),
    )
    if include_composites:
        registry.register_composite(inner)
        if name == IMAGE_LEVEL_2:
            registry.register_composite(outer)
    if name == IMAGE_LEVEL_2:
        return _wrap("image", outer, "blend_source.data"), registry
    return _wrap("image", inner), registry
