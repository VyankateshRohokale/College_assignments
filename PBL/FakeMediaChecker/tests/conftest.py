import pytest

from fmc import synth


@pytest.fixture(scope="session")
def demo(tmp_path_factory):
    """Deterministic showcase images (real sample photos + deliberate edits)."""
    d = tmp_path_factory.mktemp("demo")
    synth.write_demo_set(d)
    return d
