"""Definitions for reusable graphs assembled from registered node types."""

from typing import TYPE_CHECKING
from uuid import uuid4

from pydantic import BaseModel, ConfigDict

from .graph import Graph
from .node import BaseNode, NodeSpec, PortSpec
from .unroll import plan_graph

if TYPE_CHECKING:
    from .registry import NodeRegistry


class CompositeDefinition(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    type_id: str
    title: str
    graph: Graph
    feedback_edge_ids: frozenset[str] = frozenset()

    def boundary(
        self, registry: "NodeRegistry"
    ) -> tuple[dict[str, tuple[PortSpec, ...]], dict[str, tuple[PortSpec, ...]]]:
        connected_inputs = {(edge.dst_node, edge.dst_port) for edge in self.graph.edges}
        connected_outputs = {
            (edge.src_node, edge.src_port)
            for edge in self.graph.edges
            if edge.edge_id not in self.feedback_edge_ids
        }
        inputs: dict[str, tuple[PortSpec, ...]] = {}
        outputs: dict[str, tuple[PortSpec, ...]] = {}
        for node in self.graph.nodes:
            spec = registry.resolve(node.type_id).spec
            inputs[node.node_id] = tuple(
                port
                for port in spec.inputs
                if (node.node_id, port.name) not in connected_inputs and port.max_connections == 1
            )
            outputs[node.node_id] = tuple(
                port for port in spec.outputs if (node.node_id, port.name) not in connected_outputs
            )
        return inputs, outputs

    def node_type(self, registry: "NodeRegistry") -> type[BaseNode]:
        graph = self.graph
        if not graph.nodes:
            raise ValueError("The canvas is empty.")
        graph.validate_connections(registry)
        graph.validate_feedback()
        plan_graph(graph, None, self.feedback_edge_ids)
        for node in graph.nodes:
            registry.resolve(node.type_id).validate_params(node.params)
        inputs, outputs = self.boundary(registry)

        class CompositeNode(BaseNode):
            def process(self, inputs: object) -> dict[str, object]:
                raise RuntimeError("Composite nodes require the graph executor")

        CompositeNode.spec = NodeSpec(
            type_id=self.type_id,
            title=self.title,
            category="Composites",
            inputs=tuple(
                PortSpec(name=f"{node_id}.{port.name}", dtype=port.dtype)
                for node_id, ports in inputs.items()
                for port in ports
            ),
            outputs=tuple(
                PortSpec(name=f"{node_id}.{port.name}", dtype=port.dtype, max_connections=None)
                for node_id, ports in outputs.items()
                for port in ports
            ),
        )
        return CompositeNode

    @classmethod
    def create(
        cls, title: str, graph: Graph, feedback_edge_ids: frozenset[str]
    ) -> "CompositeDefinition":
        return cls(
            type_id=f"composite.{uuid4().hex}",
            title=title.strip(),
            graph=graph.model_copy(deep=True),
            feedback_edge_ids=feedback_edge_ids,
        )
