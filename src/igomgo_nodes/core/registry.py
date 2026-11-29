"""Explicit registration of trusted consumer node classes."""

from copy import copy
from graphlib import CycleError, TopologicalSorter
from inspect import isabstract
from typing import TYPE_CHECKING

from .node import BaseNode, NodeSpec

if TYPE_CHECKING:
    from .composite import CompositeDefinition


class NodeRegistry:
    def __init__(self) -> None:
        self._types: dict[str, type[BaseNode]] = {}
        self._composites: dict[str, CompositeDefinition] = {}
        self._composite_types: dict[str, type[BaseNode]] = {}

    def __getstate__(self) -> dict[str, object]:
        return {key: value for key, value in vars(self).items() if key != "_composite_types"}

    def __setstate__(self, state: dict[str, object]) -> None:
        vars(self).update(state)
        self._types = self._types.copy()
        self._composites = self._composites.copy()
        self._composite_types = {}
        for type_id, definition in self._composites.items():
            self._composite_types[type_id] = definition.node_type(self)

    def register_composite(self, definition: "CompositeDefinition") -> None:
        type_id = definition.type_id
        if type_id in self._types or type_id in self._composites:
            raise ValueError(f"Node type already registered: {type_id}")
        if not definition.title.strip() or len(definition.title) > 100:
            raise ValueError("Enter a composite name of 1 to 100 characters.")
        if any(
            item.title.casefold() == definition.title.casefold()
            for item in self._composites.values()
        ):
            raise ValueError("A composite with this name already exists.")
        definition = definition.model_copy(deep=True)
        self._composite_types[type_id] = definition.node_type(self)
        self._composites[type_id] = definition

    def composite_definitions(self) -> tuple["CompositeDefinition", ...]:
        return tuple(item.model_copy(deep=True) for item in self._composites.values())

    def with_composites(self, definitions: tuple["CompositeDefinition", ...]) -> "NodeRegistry":
        candidate = copy(self)
        for definition in definitions:
            existing = candidate.composite(definition.type_id)
            if existing is None:
                candidate.register_composite(definition)
            elif existing != definition:
                raise ValueError(f"Conflicting composite definition: {definition.type_id}")
        return candidate

    def with_updated_composite(self, definition: "CompositeDefinition") -> "NodeRegistry":
        if definition.type_id not in self._composites:
            raise ValueError(f"Unknown composite: {definition.type_id}")
        definitions = {**self._composites, definition.type_id: definition}
        dependencies = {
            type_id: {node.type_id for node in item.graph.nodes if node.type_id in definitions}
            for type_id, item in definitions.items()
        }
        try:
            order = tuple(TopologicalSorter(dependencies).static_order())
        except CycleError as error:
            raise ValueError(
                "Composite definitions cannot contain themselves through nesting."
            ) from error

        candidate = copy(self)
        candidate._composites.clear()
        candidate._composite_types.clear()
        for type_id in order:
            candidate.register_composite(definitions[type_id])
        return candidate

    def composite(self, type_id: str) -> "CompositeDefinition | None":
        return self._composites.get(type_id)

    def register(self, node_type: type[BaseNode]) -> None:
        if not issubclass(node_type, BaseNode) or isabstract(node_type):
            raise TypeError("Only concrete BaseNode subclasses can be registered")
        spec = getattr(node_type, "spec", None)
        if not isinstance(spec, NodeSpec):
            raise TypeError("Node class must declare a NodeSpec")
        if spec.type_id in self._types or spec.type_id in self._composites:
            raise ValueError(f"Node type already registered: {spec.type_id}")
        self._types[spec.type_id] = node_type

    def resolve(self, type_id: str) -> type[BaseNode]:
        if type_id in self._composite_types:
            return self._composite_types[type_id]
        try:
            return self._types[type_id]
        except KeyError:
            raise KeyError(f"Unknown node type: {type_id}") from None

    def node_types(self) -> tuple[type[BaseNode], ...]:
        return (*self._types.values(), *self._composite_types.values())
