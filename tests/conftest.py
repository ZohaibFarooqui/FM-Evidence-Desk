import pytest

from fmdesk.synth import SCENARIOS, generate_case
from fmdesk.synth.render import write_bundle


@pytest.fixture(scope="session")
def rendered(tmp_path_factory):
    """Every synthetic scenario rendered once: {scenario: (folder, bundle)}."""
    root = tmp_path_factory.mktemp("synthetic")
    out = {}
    for name in SCENARIOS:
        b = generate_case(name, 20261203)
        write_bundle(b, root / name)
        out[name] = (root / name, b)
    return out
