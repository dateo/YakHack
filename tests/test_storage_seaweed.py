"""STORAGE_BACKEND=seaweedfs: S3 and the filer are two doors to the same files (#35)."""
import io
from types import SimpleNamespace

import pytest
from botocore.exceptions import ClientError

import seaweed_storage

FILER = "http://filer:8888"


class FakeSeaweed:
    """One SeaweedFS: S3 objects live on the filer under /buckets/<bucket>/."""

    def __init__(self, s3_down=False):
        self.files = {}  # filer path -> bytes
        self.s3_down = s3_down
        self.s3_calls = 0

    # --- S3 gateway ---
    def _s3(self):
        self.s3_calls += 1
        if self.s3_down:
            raise ConnectionError("Connection was closed before we received a valid response")

    def list_buckets(self):
        self._s3()
        return {"Buckets": [{"Name": "yakhack"}]}

    def head_bucket(self, Bucket):
        self._s3()

    def put_object(self, Bucket, Key, Body, ContentType):
        self._s3()
        self.files[f"/buckets/{Bucket}/{Key}"] = Body

    def upload_fileobj(self, fileobj, bucket, key, ExtraArgs):
        self._s3()
        self.files[f"/buckets/{bucket}/{key}"] = fileobj.read()

    def get_object(self, Bucket, Key):
        self._s3()
        path = f"/buckets/{Bucket}/{Key}"
        if path not in self.files:
            raise ClientError({"Error": {"Code": "NoSuchKey"}}, "GetObject")
        return {"Body": io.BytesIO(self.files[path])}

    def head_object(self, Bucket, Key):
        self._s3()
        if f"/buckets/{Bucket}/{Key}" not in self.files:
            raise ClientError({"Error": {"Code": "404"}}, "HeadObject")

    def delete_object(self, Bucket, Key):
        self._s3()
        self.files.pop(f"/buckets/{Bucket}/{Key}", None)

    # --- filer HTTP API ---
    def _path(self, url):
        assert url.startswith(FILER), url
        return url[len(FILER):].split("?")[0]

    def get(self, url, timeout=None):
        path = self._path(url)
        if path.endswith("/"):  # directory listing
            prefix = path if path != "/" else "/"
            names = {p[len(prefix):].split("/")[0] for p in self.files if p.startswith(prefix)}
            # the format of SeaweedFS 3.84 (FullPath, Mode with Go's ModeDir bit, top-level FileSize)
            entries = [
                {"FullPath": f"{prefix}{n}", "Mtime": "2026-11-28T14:15:49Z",
                 "Mode": 2147484159 if f"{prefix}{n}" not in self.files else 432,
                 "FileSize": len(self.files.get(f"{prefix}{n}", b""))}
                for n in sorted(names)
            ]
            ok = bool(entries) or path == "/"
            return SimpleNamespace(ok=ok, status_code=200 if ok else 404,
                                   json=lambda: {"Path": path.rstrip("/"), "Entries": entries or None})
        if path in self.files:
            return SimpleNamespace(ok=True, status_code=200, content=self.files[path])
        return SimpleNamespace(ok=False, status_code=404, content=b"")

    def head(self, url, timeout=None):
        return SimpleNamespace(status_code=200 if self._path(url) in self.files else 404)

    def post(self, url, data=None, headers=None, timeout=None):
        self.files[self._path(url)] = data.read() if hasattr(data, "read") else data
        return SimpleNamespace(ok=True, status_code=201)

    def delete(self, url, timeout=None):
        found = self.files.pop(self._path(url), None) is not None
        return SimpleNamespace(ok=found, status_code=202 if found else 404)


@pytest.fixture
def seaweed(monkeypatch):
    fake = FakeSeaweed(s3_down=True)
    clock = SimpleNamespace(now=1000.0)
    monkeypatch.setattr(seaweed_storage.boto3, "client", lambda service, **kwargs: fake)
    for name, value in {"S3_ENDPOINT": "http://s3:8333", "S3_ACCESS_KEY": "k", "S3_SECRET_KEY": "s",
                        "S3_BUCKET": "yakhack", "SEAWEED_BUCKETS_FOLDER": "/buckets"}.items():
        monkeypatch.setattr(seaweed_storage, name, value)
    for method in ("get", "head", "post", "delete"):
        monkeypatch.setattr(seaweed_storage.requests, method, getattr(fake, method))
    monkeypatch.setattr(seaweed_storage.time, "monotonic", lambda: clock.now)
    fake.clock = clock
    return fake


def make_storage():
    return seaweed_storage.SeaweedStorage(filer_url=FILER, backend="seaweedfs")


def test_s3_down_at_startup_is_tried_again_and_then_used(seaweed):
    storage = make_storage()
    assert storage.s3_available is False

    assert storage.save_file("Pod/a.mp3", b"early")  # S3 still down: through the filer
    seaweed.s3_down = False
    calls = seaweed.s3_calls
    assert storage.read_file("Pod/a.mp3") == b"early"  # within 30 s: no new S3 check
    assert seaweed.s3_calls == calls

    seaweed.clock.now += storage.S3_RETRY_SECONDS
    assert storage.save_file("Pod/b.mp3", io.BytesIO(b"late"), "audio/mpeg")
    assert storage.s3_available is True
    assert seaweed.files["/buckets/yakhack/Pod/b.mp3"] == b"late"


def test_filer_and_s3_see_the_same_files(seaweed):
    """The e2e failure: saved over S3, read by a storage that fell back to the filer."""
    seaweed.s3_down = False
    by_s3 = make_storage()
    assert by_s3.save_file("Pod/a.mp3", io.BytesIO(b"audio"), "audio/mpeg")

    seaweed.s3_down = True
    by_filer = make_storage()
    assert by_filer.read_file("Pod/a.mp3") == b"audio"
    assert by_filer.file_exists("Pod/a.mp3")

    assert by_filer.save_file("Pod/c.mp3", b"filer")
    seaweed.s3_down = False
    assert by_s3.read_file("Pod/c.mp3") == b"filer"


def test_files_older_versions_wrote_through_the_filer_stay_reachable(seaweed):
    seaweed.files["/yakhack/Old/x.mp3"] = b"old"
    storage = make_storage()  # S3 down: filer
    assert storage.read_file("Old/x.mp3") == b"old"
    assert storage.file_exists("Old/x.mp3")
    assert [f["path"] for f in storage.find_files_recursive(file_extensions=[".mp3"])] == ["Old/x.mp3"]
    assert storage.delete_file("Old/x.mp3") and "/yakhack/Old/x.mp3" not in seaweed.files


def test_listing_through_the_filer_covers_both_folders_once(seaweed):
    seaweed.files.update({"/buckets/yakhack/Pod/a.mp3": b"a", "/yakhack/Pod/old.mp3": b"o", "/yakhack/Pod/a.mp3": b"dup"})
    storage = make_storage()
    paths = sorted(f["path"] for f in storage.find_files_recursive(file_extensions=[".mp3"]))
    assert paths == ["Pod/a.mp3", "Pod/old.mp3"]


def test_missing_file_reads_as_none(seaweed):
    assert make_storage().read_file("Pod/none.mp3") is None


def test_setup_check_reports_s3_once_it_is_back(seaweed):
    storage = make_storage()
    status = storage.validate_setup()
    assert status["filer_ok"] is True and status["s3_available"] is False and status["connection_method"] == "filer"
    seaweed.s3_down = False
    status = storage.validate_setup()
    assert status["s3_available"] is True and status["connection_method"] == "s3"


def test_older_filer_listing_format_still_works():
    entry = {"Name": "a.mp3", "Attributes": {"IsDirectory": False, "FileSize": 5, "Mtime": 1}}
    assert seaweed_storage._filer_entry(entry) == ("a.mp3", False, 5, 1)
    folder = {"FullPath": "/buckets/yakhack", "Mode": 2147484159, "FileSize": 0}
    assert seaweed_storage._filer_entry(folder)[:2] == ("yakhack", True)
