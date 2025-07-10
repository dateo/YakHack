import os
import json
import requests
from typing import Optional


class SeaweedStorage:
    def __init__(self, filer_url: str, bucket: str):
        """
        Initialize SeaweedStorage.

        Args:
            filer_url: URL to the SeaweedFS filer, e.g. http://localhost:8888
            bucket: Top-level directory to use (like a bucket)
        """
        self.filer_url = filer_url.rstrip('/')
        self.bucket = bucket.strip('/')
        self._ensure_bucket_exists()

    def _build_url(self, path: str) -> str:
        return f"{self.filer_url}/{self.bucket}/{path.lstrip('/')}"

    def _ensure_bucket_exists(self):
        """Ensure the bucket directory exists."""
        url = self._build_url("")
        response = requests.get(url)
        if response.status_code == 404:
            dummy_path = self._build_url(".init")
            requests.post(dummy_path, data=b"init")
            requests.delete(dummy_path)

    def create_directory(self, dir_path: str):
        """Create an empty directory."""
        full_path = self._build_url(dir_path.strip('/') + "/.init")
        requests.post(full_path, data=b"init")
        requests.delete(full_path)

    def save_file(self, path: str, content: bytes, content_type: str = "application/octet-stream", metadata: dict = None) -> bool:
        """Save file content to SeaweedFS."""
        url = self._build_url(path)
        headers = {"Content-Type": content_type}
        
        if metadata:
            for key, value in metadata.items():
                headers[f"X-Metadata-{key}"] = str(value)
        
        response = requests.post(url, data=content, headers=headers)
        return response.ok

    def save_file_from_path(self, local_file_path: str, dest_path: str, content_type: Optional[str] = None, metadata: dict = None) -> bool:
        """Save file from local path to SeaweedFS."""
        with open(local_file_path, "rb") as f:
            data = f.read()
        if content_type is None:
            ext = os.path.splitext(local_file_path)[-1]
            content_type = {
                ".txt": "text/plain",
                ".json": "application/json", 
                ".jpg": "image/jpeg",
                ".jpeg": "image/jpeg",
                ".png": "image/png",
                ".pdf": "application/pdf",
                ".mp3": "audio/mpeg",
                ".wav": "audio/wav"
            }.get(ext, "application/octet-stream")
        return self.save_file(dest_path, data, content_type, metadata)

    def read_file(self, path: str) -> Optional[bytes]:
        """Read file content from SeaweedFS."""
        url = self._build_url(path)
        response = requests.get(url)
        return response.content if response.ok else None

    def read_json(self, path: str) -> Optional[dict]:
        """Read JSON file from SeaweedFS."""
        content = self.read_file(path)
        if content:
            try:
                return json.loads(content)
            except json.JSONDecodeError:
                return None
        return None

    def save_json(self, path: str, data: dict) -> bool:
        """Save JSON data to SeaweedFS."""
        return self.save_file(path, json.dumps(data, indent=2).encode("utf-8"), content_type="application/json")

    def list_files(self, dir_path: str = "") -> list[str]:
        """List files in a directory."""
        url = self._build_url(dir_path.strip('/') + "/")
        headers = {"Accept": "application/json"}
        response = requests.get(url, headers=headers)
        if not response.ok:
            return []
        
        try:
            data = response.json()
            entries = data.get("Entries", [])
            return [entry["name"] for entry in entries if not entry.get("isDirectory", False)]
        except (json.JSONDecodeError, KeyError):
            return []

    def delete_file(self, path: str) -> bool:
        """Delete a file from SeaweedFS."""
        url = self._build_url(path)
        response = requests.delete(url)
        return response.status_code in (200, 202, 204)

    def file_exists(self, path: str) -> bool:
        """Check if a file exists in SeaweedFS."""
        url = self._build_url(path)
        response = requests.head(url)
        return response.status_code == 200

    def get_file_url(self, path: str) -> str:
        """Get the public URL for a file."""
        return self._build_url(path)