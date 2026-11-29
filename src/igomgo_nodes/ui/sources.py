"""Session-owned file slots for consumer-defined canvas inputs."""

from string import ascii_uppercase


class SourceFiles:
    """Keep validated uploads and port assignments outside the graph document."""

    def __init__(self, *, max_total_bytes: int) -> None:
        if max_total_bytes <= 0:
            raise ValueError("The source file limit must be positive")
        self._max_total_bytes = max_total_bytes
        self._files: dict[str, tuple[str, bytes]] = {}
        self._bindings: dict[tuple[str, str], str] = {}
        self.revision = 0

    def names(self) -> dict[str, str]:
        return {slot: self._files[slot][0] for slot in sorted(self._files)}

    def add(self, filename: str, data: bytes) -> str:
        slot = next((letter for letter in ascii_uppercase if letter not in self._files), None)
        if slot is None:
            raise ValueError("Remove a source before adding another file (26 sources maximum)")
        if len(data) + sum(len(item[1]) for item in self._files.values()) > self._max_total_bytes:
            raise ValueError("Source files exceed the session's total size limit")
        self._files[slot] = (filename, data)
        return slot

    def remove(self, slot: str) -> None:
        del self._files[slot]
        self.retain_endpoints({key for key, value in self._bindings.items() if value != slot})

    def bind(self, node: str, port: str, slot: str | None) -> None:
        if slot is not None and slot not in self._files:
            raise ValueError("This source file is no longer available")
        key = (node, port)
        if self._bindings.get(key) == slot:
            return
        if slot is None:
            self._bindings.pop(key)
        else:
            self._bindings[key] = slot
        self.revision += 1

    def slot_for(self, node: str, port: str) -> str | None:
        return self._bindings.get((node, port))

    def assigned(self) -> dict[tuple[str, str], bytes]:
        return {key: self._files[slot][1] for key, slot in self._bindings.items()}

    def retain_endpoints(self, endpoints: set[tuple[str, str]]) -> None:
        for node, port in self._bindings.keys() - endpoints:
            self.bind(node, port, None)
