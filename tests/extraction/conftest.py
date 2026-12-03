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


@pytest.fixture(autouse=True)
def no_hosted_keys(monkeypatch):
    """Tests never reach a hosted API: keys are removed and the network helpers are blocked."""
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    import fmdesk.extraction.gemini_provider as g

    def blocked(*a, **k):
        raise AssertionError("network call attempted in a test")

    monkeypatch.setattr(g, "_httpx_post", blocked)
