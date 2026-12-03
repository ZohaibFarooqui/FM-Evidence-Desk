import pytest


@pytest.fixture(autouse=True)
def no_hosted_keys(monkeypatch):
    """Tests never reach a hosted API: keys are removed and the network helpers are blocked."""
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    import fmdesk.extraction.gemini_provider as g

    def blocked(*a, **k):
        raise AssertionError("network call attempted in a test")

    monkeypatch.setattr(g, "_httpx_post", blocked)
