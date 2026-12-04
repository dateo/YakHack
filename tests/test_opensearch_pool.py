"""The search index client keeps several connections, so parallel work does not discard them."""
from runner import opensearch_service
from runner.opensearch_service import OpenSearchService, pool_size


def test_the_client_keeps_a_pool_of_connections(monkeypatch):
    monkeypatch.setattr(opensearch_service.hardware_manager, "get_or_load", lambda key, loader: loader())
    monkeypatch.delenv("OPENSEARCH_POOL_SIZE", raising=False)
    client = OpenSearchService()._load_client()
    assert client.transport.connection_pool.connections[0].pool.pool.maxsize == 16
    monkeypatch.setenv("OPENSEARCH_POOL_SIZE", "4")
    assert OpenSearchService()._load_client().transport.connection_pool.connections[0].pool.pool.maxsize == 4
    monkeypatch.setenv("OPENSEARCH_POOL_SIZE", "many")
    assert pool_size() == 16
