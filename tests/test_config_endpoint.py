"""OPENSEARCH_ENDPOINT may be a host, host:port or a full URL."""
import pytest

from config import parse_opensearch_endpoint


@pytest.mark.parametrize("endpoint,port,expected", [
    ("opensearch-node1", "9200", ("opensearch-node1", 9200, True)),
    ("localhost:9201", "9200", ("localhost", 9201, True)),
    ("https://opensearch-client.opsanio.svc.cluster.local:9200", "9200", ("opensearch-client.opsanio.svc.cluster.local", 9200, True)),
    ("http://localhost:9200/", "9200", ("localhost", 9200, False)),
    ("https://search.example.com", "443", ("search.example.com", 443, True)),
])
def test_parse_opensearch_endpoint(endpoint, port, expected):
    assert parse_opensearch_endpoint(endpoint, port) == expected
