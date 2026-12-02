"""Shared test settings."""
import pytest


@pytest.fixture(autouse=True)
def _no_embedding_model_for_snapping(monkeypatch):
    """Citation snapping (#51) uses word overlap in tests; loading the embedding model is slow and needs the network."""
    monkeypatch.setenv("SUPPORT_SNAP_EMBEDDINGS", "off")
