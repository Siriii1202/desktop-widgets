from types import SimpleNamespace

import pytest

from desktop_widgets.glass import RoundedGlass


@pytest.mark.parametrize("scale", [1, 1.25, 1.5, 2])
def test_full_size_glass_and_radius_share_the_same_scale(scale):
    pytest.importorskip("winrt.windows.foundation.numerics")
    effect = RoundedGlass.__new__(RoundedGlass)
    effect.visual = SimpleNamespace()
    effect.geometry = SimpleNamespace()
    effect.resize(350, 430, scale, 16)
    assert effect.visual.size.x == 350 * scale
    assert effect.visual.size.y == 430 * scale
    assert effect.geometry.size == effect.visual.size
    assert effect.geometry.corner_radius.x == 16 * scale
    assert effect.geometry.corner_radius.y == 16 * scale
