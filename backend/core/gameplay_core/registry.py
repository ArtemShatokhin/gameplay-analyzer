"""Finds step plugins through the entry-point group `gameplay_analyzer.steps`, named `<slot>.<name>`."""

from collections.abc import Iterable
from importlib.metadata import EntryPoint, entry_points

from gameplay_core.steps import SLOTS, Step

GROUP = "gameplay_analyzer.steps"


class UnknownPlugin(LookupError):
    pass


class Registry:
    def __init__(self, eps: Iterable[EntryPoint] | None = None):
        self._eps: dict[tuple[str, str], EntryPoint] = {}
        for ep in entry_points(group=GROUP) if eps is None else eps:
            slot, _, name = ep.name.partition(".")
            if slot not in SLOTS or not name:
                raise ValueError(f"entry point {ep.name!r}: expected '<slot>.<name>' with a slot from {SLOTS}")
            self._eps[(slot, name)] = ep

    def plugins(self) -> dict[str, list[str]]:
        out: dict[str, list[str]] = {}
        for slot, name in sorted(self._eps, key=lambda k: (SLOTS.index(k[0]), k[1])):
            out.setdefault(slot, []).append(name)
        return out

    def get(self, slot: str, name: str) -> Step:
        ep = self._eps.get((slot, name))
        if ep is None:
            known = ", ".join(f"{s}.{n}" for s, n in self._eps) or "none"
            raise UnknownPlugin(f"no plugin {slot}.{name}; registered: {known}")
        step = ep.load()()
        if (step.slot, step.name) != (slot, name) or not isinstance(step, Step):
            raise ValueError(
                f"entry point {ep.name} loads {type(step).__name__}, which is "
                f"{getattr(step, 'slot', '?')}.{getattr(step, 'name', '?')} or not a step"
            )
        return step
