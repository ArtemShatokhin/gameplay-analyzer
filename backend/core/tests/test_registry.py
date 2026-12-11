from importlib.metadata import EntryPoint

import pytest

from gameplay_core.registry import GROUP, Registry, UnknownPlugin


class Good:
    slot, name, version = "heatmap", "good", "1"

    def run(self, ctx, inputs):
        return None


class Mislabelled(Good):
    name = "other"


def ep(name, target):
    return EntryPoint(name=name, value=f"{__name__}:{target}", group=GROUP)


def test_lists_plugins_per_slot_and_builds_one_by_slot_and_name():
    reg = Registry([ep("heatmap.good", "Good")])
    assert reg.plugins() == {"heatmap": ["good"]}
    assert isinstance(reg.get("heatmap", "good"), Good)


def test_unknown_plugin_names_what_is_available():
    reg = Registry([ep("heatmap.good", "Good")])
    with pytest.raises(UnknownPlugin, match="heatmap.good"):
        reg.get("heatmap", "missing")


def test_entry_point_name_must_match_the_class():
    with pytest.raises(ValueError, match="heatmap.bad"):
        Registry([ep("heatmap.bad", "Mislabelled")]).get("heatmap", "bad")


def test_entry_point_slot_must_be_known():
    with pytest.raises(ValueError, match="slot"):
        Registry([ep("colour.good", "Good")])
