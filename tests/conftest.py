"""Shared test settings."""
import pytest


@pytest.fixture(autouse=True)
def _no_embedding_model_for_snapping(monkeypatch):
    """Citation snapping (#51) uses word overlap in tests; loading the embedding model is slow and needs the network."""
    monkeypatch.setenv("SUPPORT_SNAP_EMBEDDINGS", "off")


@pytest.fixture(autouse=True)
def _models_are_there(monkeypatch, request):
    """Tests use fake models; tests/test_model_catalog.py checks the real look-up."""
    if request.module.__name__.rsplit(".", 1)[-1] != "test_model_catalog":
        import model_catalog

        monkeypatch.setattr(model_catalog, "installed", lambda model: True)
