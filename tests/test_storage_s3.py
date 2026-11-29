"""STORAGE_BACKEND=s3: any S3-compatible server, no SeaweedFS filer."""
import io

import pytest
from botocore.exceptions import ClientError

import seaweed_storage


class FakeS3:
    def __init__(self, down=False):
        self.objects, self.calls, self.down = {}, [], down

    def _check(self):
        if self.down:
            raise ConnectionError("NAS unreachable")

    def list_buckets(self):
        self._check()
        return {"Buckets": [{"Name": "yakhack"}]}

    def head_bucket(self, Bucket):
        self._check()

    def put_object(self, Bucket, Key, Body, ContentType):
        self._check()
        self.calls.append(("put_object", Key))
        self.objects[Key] = Body

    def upload_fileobj(self, fileobj, bucket, key, ExtraArgs):
        self._check()
        self.calls.append(("upload_fileobj", key, ExtraArgs["ContentType"]))
        self.objects[key] = fileobj.read()

    def get_object(self, Bucket, Key):
        self._check()
        return {"Body": io.BytesIO(self.objects[Key])}

    def head_object(self, Bucket, Key):
        self._check()
        if Key not in self.objects:
            raise ClientError({"Error": {"Code": "404"}}, "HeadObject")

    def delete_object(self, Bucket, Key):
        self._check()
        self.objects.pop(Key, None)

    def get_paginator(self, name):
        objects = self.objects

        class P:
            def paginate(self, Bucket, Prefix):
                from datetime import datetime

                return [{"Contents": [{"Key": k, "Size": len(v), "LastModified": datetime(2026, 1, 1)} for k, v in objects.items()]}]

        return P()


@pytest.fixture
def make(monkeypatch):
    created = {}

    def factory(fake=None, **settings):
        fake = fake or FakeS3()

        def client(service, **kwargs):
            created.update(kwargs)
            return fake

        monkeypatch.setattr(seaweed_storage.boto3, "client", client)
        values = {"S3_ENDPOINT": "https://nas.local:9000", "S3_ACCESS_KEY": "k", "S3_SECRET_KEY": "s",
                  "S3_BUCKET": "yakhack", "S3_REGION": "us-east-1", "S3_ADDRESSING_STYLE": "path",
                  "S3_VERIFY_TLS": True, "S3_CA_BUNDLE": None, **settings}
        for name, value in values.items():
            monkeypatch.setattr(seaweed_storage, name, value)
        # any filer request would be a bug in s3 mode
        monkeypatch.setattr(seaweed_storage.requests, "get", lambda *a, **k: pytest.fail("filer used"))
        monkeypatch.setattr(seaweed_storage.requests, "post", lambda *a, **k: pytest.fail("filer used"))
        return seaweed_storage.SeaweedStorage(backend="s3"), fake, created

    return factory


def test_s3_mode_needs_no_filer_and_does_everything_over_s3(make):
    storage, fake, _ = make()
    assert storage.filer_url == "" and storage.validate_setup()["bucket_ok"] is True
    assert storage.save_file("Pod/a.mp3", io.BytesIO(b"audio"), "audio/mpeg")
    assert fake.calls[-1] == ("upload_fileobj", "Pod/a.mp3", "audio/mpeg")  # multipart-capable for large files
    assert storage.save_file("Pod/b.txt", b"x")
    assert storage.file_exists("Pod/a.mp3") and not storage.file_exists("Pod/nope.mp3")
    assert storage.read_file("Pod/a.mp3") == b"audio"
    assert [f["path"] for f in storage.find_files_recursive(file_extensions=[".mp3"])] == ["Pod/a.mp3"]
    assert storage.delete_file("Pod/a.mp3") and not storage.file_exists("Pod/a.mp3")


def test_client_settings_for_a_nas(make):
    _, _, created = make(S3_REGION="garage", S3_ADDRESSING_STYLE="virtual", S3_CA_BUNDLE="/etc/ssl/nas-ca.pem")
    assert created["endpoint_url"] == "https://nas.local:9000"
    assert created["region_name"] == "garage"
    assert created["verify"] == "/etc/ssl/nas-ca.pem"
    assert created["config"].s3["addressing_style"] == "virtual"


def test_tls_check_can_be_switched_off(make):
    _, _, created = make(S3_VERIFY_TLS=False)
    assert created["verify"] is False


def test_storage_recovers_when_the_nas_comes_back(make):
    fake = FakeS3(down=True)
    storage, fake, _ = make(fake)
    status = storage.validate_setup()
    assert status["bucket_ok"] is False and "NAS unreachable" in "; ".join(status["errors"])
    assert storage.read_file("Pod/a.mp3") is None  # fails cleanly, no filer fallback
    fake.down = False
    assert storage.validate_setup()["bucket_ok"] is True
    assert storage.save_file("Pod/a.mp3", b"audio") and storage.read_file("Pod/a.mp3") == b"audio"
