from runner.opensearch_service import OpenSearchService


class ExistsClient:
    def __init__(self, value):
        self.value = value

    def exists(self, *, index, id):
        return self.value


class Get404Client:
    def exists(self, *, index, id):
        raise TypeError("exists not supported")

    def get(self, *, index, id):
        err = Exception('NotFoundError(404, \'{"_index":"yakhack_index","_id":"missing","found":false}\')')
        err.status = 404
        raise err


class GetHitClient:
    def exists(self, *, index, id):
        raise TypeError("exists not supported")

    def get(self, *, index, id):
        return {"_id": id, "found": True}


def test_check_episode_exists_uses_exists_api():
    service = OpenSearchService()
    service.init = lambda: (ExistsClient(True), None, "yakhack_index", {})

    assert service.check_episode_exists("episode-1") is True


def test_check_episode_exists_returns_false_for_404_get():
    service = OpenSearchService()
    service.init = lambda: (Get404Client(), None, "yakhack_index", {})

    assert service.check_episode_exists("missing") is False


def test_check_episode_exists_falls_back_to_get_success():
    service = OpenSearchService()
    service.init = lambda: (GetHitClient(), None, "yakhack_index", {})

    assert service.check_episode_exists("episode-1") is True
