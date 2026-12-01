import os
import time
import requests
from typing import Optional, List, Dict, Any, BinaryIO, Union
from urllib.parse import urlparse, urlunparse
import boto3
from botocore.config import Config
from botocore.exceptions import ClientError
from logger import logger

from config import (
    SEAWEED_BUCKETS_FOLDER,
    SEAWEED_FILER_URL,
    SEAWEED_JWT_SECRET_KEY,
    STORAGE_BACKEND,
    S3_ENDPOINT,
    S3_ACCESS_KEY,
    S3_SECRET_KEY,
    S3_BUCKET,
    S3_REGION,
    S3_ADDRESSING_STYLE,
    S3_VERIFY_TLS,
    S3_CA_BUNDLE,
)


GO_MODE_DIR = 1 << 31  # os.ModeDir in the filer's "Mode"


def _filer_entry(entry: Dict[str, Any]):
    """
    (name, is_directory, size, mtime) of one entry in a filer directory listing.

    Current SeaweedFS lists {"FullPath", "Mode", "FileSize", "Mtime", ...};
    older versions nested the attributes ({"Name", "Attributes": {...}}).
    """
    attributes = entry.get("Attributes") or {}
    name = entry.get("Name") or os.path.basename(str(entry.get("FullPath") or "").rstrip("/"))
    mode = entry.get("Mode", attributes.get("Mode", 0)) or 0
    is_directory = bool(attributes.get("IsDirectory")) or bool(int(mode) & GO_MODE_DIR)
    size = entry.get("FileSize", attributes.get("FileSize", 0)) or 0
    mtime = entry.get("Mtime", attributes.get("Mtime", 0)) or 0
    return name, is_directory, size, mtime


class SeaweedStorage:
    """
    Audio storage over the S3 API.

    STORAGE_BACKEND=seaweedfs (default): SeaweedFS, with its filer API as a
    fallback when S3 is not available. STORAGE_BACKEND=s3: any S3-compatible
    server (MinIO, Garage, a NAS's S3 service); there is no filer, so every
    operation goes through S3. Settings come from config.py (.env).

    With SeaweedFS, S3 and the filer see the same files: the S3 gateway keeps
    bucket contents under SEAWEED_BUCKETS_FOLDER (default /buckets) on the
    filer, so the filer fallback reads and writes /buckets/<bucket>/<path>.
    Files that older versions wrote through the filer to /<bucket>/<path>
    stay readable (#35).

    If S3 is not reachable when the storage starts (SeaweedFS still booting),
    it is tried again on use, at most every S3_RETRY_SECONDS, instead of the
    storage staying on the filer for good (#35).
    """

    S3_RETRY_SECONDS = 30.0
    def __init__(self, filer_url: str = None, bucket: str = None, use_s3: bool = True, prefer_s3: bool = True,
                 backend: str = None):
        self.backend = (backend or STORAGE_BACKEND or "seaweedfs").lower()
        self.s3_only = self.backend == "s3"
        self.filer_url = "" if self.s3_only else self._normalize_client_url((filer_url or SEAWEED_FILER_URL or "").rstrip('/'))
        self.bucket = (bucket or S3_BUCKET).strip('/')
        self.use_s3 = use_s3 or self.s3_only
        self.prefer_s3 = prefer_s3 or self.s3_only
        
        self.s3_endpoint = self._normalize_client_url(S3_ENDPOINT)
        self.s3_access_key = S3_ACCESS_KEY
        self.s3_secret_key = S3_SECRET_KEY
        self.jwt_secret = SEAWEED_JWT_SECRET_KEY
        
        self.s3_client = None
        self.s3_available = False
        self._s3_checked_at = 0.0
        logger.info("=" * 60)
        
        if self.use_s3 and self.s3_access_key and self.s3_secret_key and self.s3_endpoint:
            try:
                self.s3_client = boto3.client(
                    's3',
                    endpoint_url=self.s3_endpoint,
                    aws_access_key_id=self.s3_access_key,
                    aws_secret_access_key=self.s3_secret_key,
                    region_name=S3_REGION,
                    # a CA file for a NAS's own certificate, else on/off
                    verify=S3_CA_BUNDLE or S3_VERIFY_TLS,
                    config=Config(
                        signature_version='s3v4',
                        s3={'addressing_style': S3_ADDRESSING_STYLE if S3_ADDRESSING_STYLE in ('path', 'virtual') else 'path'},
                        connect_timeout=10,
                        read_timeout=120,
                        retries={'max_attempts': 3, 'mode': 'standard'},
                    )
                )
            except Exception as e:  # a configuration error: nothing to retry
                logger.warning(f"  S3 client could not be created: {e}")
                self.s3_client = None
            if self.s3_client is not None:
                self._check_s3()
        
        logger.info(f" [STORAGE] Audio storage initialized ({'S3' if self.s3_only else 'SeaweedFS'})")
        if not self.s3_only:
            logger.info(f"   Filer URL: {self.filer_url}")
        logger.info(f"   Bucket: '{self.bucket}'")
        logger.info(f"    Configuration from config.py (.env file)")
        
        logger.info(f"    API Status:")
        if not self.s3_only:
            logger.info(f"       Filer API: Available")
        if self.s3_available:
            logger.info(f"       S3 API:  Available")
            logger.info(f"       S3 Endpoint: {self.s3_endpoint}")
            logger.info(f"       Access Key: {self.s3_access_key}")
            logger.info(f"       Preferred Method: {'S3' if self.prefer_s3 else 'Filer'}")
        elif self.s3_only:
            logger.error(f"       S3 API:  Unavailable at {self.s3_endpoint}; uploads and audio will fail until it is reachable")
        elif self.s3_client is not None:
            logger.warning(f"       S3 API:  Not reachable yet; using the Filer API and trying S3 again every {self.S3_RETRY_SECONDS:.0f} s")
        else:
            logger.error(f"       S3 API:  Not configured")
            logger.error(f"       Will use Filer API only")
        
        if not self.s3_only and not self.filer_url:
            raise ValueError("SEAWEED_FILER_URL not configured in .env file")
        if not self.bucket:
            raise ValueError("SEAWEED_BUCKET not configured in .env file")

    def _normalize_client_url(self, url: str) -> str:
        """Replace bind-all hosts with a client-usable localhost target."""
        if not url:
            return url

        parsed = urlparse(url)
        hostname = parsed.hostname or ""
        if hostname != "0.0.0.0":
            return url

        netloc = parsed.netloc.replace("0.0.0.0", "127.0.0.1")
        normalized = urlunparse(parsed._replace(netloc=netloc))
        logger.warning(" Normalized SeaweedFS endpoint from %s to %s for client access", url, normalized)
        return normalized

    def validate_setup(self) -> Dict[str, Any]:
        """Validate filer and bucket accessibility for startup health checks."""
        result: Dict[str, Any] = {
            "backend": self.backend,
            "bucket": self.bucket,
            "filer_url": self.filer_url,
            "s3_endpoint": self.s3_endpoint,
            "s3_available": self.s3_available,
            "filer_ok": False,
            "filer_auth_required": False,
            "bucket_ok": False,
            "connection_method": "s3" if self._use_s3() else "filer",
            "errors": [],
        }

        if self.s3_only:
            if not self.s3_client:
                result["errors"].append(f"S3 storage at {self.s3_endpoint} is not configured or could not be reached")
            else:
                try:
                    self.s3_client.head_bucket(Bucket=self.bucket)
                    ok = True
                except ClientError as exc:
                    code = exc.response.get("Error", {}).get("Code")
                    if code in ("404", "NoSuchBucket", "NotFound"):
                        ok = self._ensure_s3_bucket_exists()
                        if not ok:
                            result["errors"].append(f"Bucket '{self.bucket}' does not exist at {self.s3_endpoint} and could not be created; create it on the storage")
                    else:
                        ok = False
                        result["errors"].append(f"Access to bucket '{self.bucket}' was refused ({code}); check the access key's permissions")
                except Exception as exc:
                    ok = False
                    result["errors"].append(f"S3 storage at {self.s3_endpoint} could not be reached: {exc}")
                if ok:
                    self.s3_available = True
                    result["s3_available"] = True
                    result["bucket_ok"] = True
            return result

        try:
            root_url = f"{self.filer_url}/?pretty=y"  # reachability; the bucket folder appears with the first file
            response = requests.get(root_url, timeout=10)
            if response.ok:
                result["filer_ok"] = True
                result["bucket_ok"] = True
            elif response.status_code in (401, 403):
                result["filer_ok"] = True
                result["filer_auth_required"] = True
                result["errors"].append(f"Filer requires auth (HTTP {response.status_code}) for {root_url}")
            else:
                result["errors"].append(f"Filer returned HTTP {response.status_code} for {root_url}")
        except Exception as exc:
            result["errors"].append(f"Filer check failed: {exc}")

        if self.s3_client:
            try:
                if self._ensure_s3_bucket_exists():
                    self.s3_client.head_bucket(Bucket=self.bucket)
                    self.s3_available = True
                    result["s3_available"] = True
                    result["bucket_ok"] = True
                    result["connection_method"] = "s3" if self._use_s3() else "filer"
            except Exception as exc:
                result["errors"].append(f"S3 bucket check failed: {exc}")

        if result["s3_available"] or (result["filer_ok"] and not result["filer_auth_required"]):
            result["bucket_ok"] = True

        return result

    def _ensure_s3_bucket_exists(self) -> bool:
        """Ensure the S3 bucket exists, create if it doesn't."""
        if not self.s3_client:
            return False

        try:
            response = self.s3_client.list_buckets()
            bucket_names = [b['Name'] for b in response.get('Buckets', [])]
            logger.info(f" Existing buckets (visible to this key): {bucket_names if bucket_names else 'None'}")

            if self.bucket in bucket_names:
                logger.info(f" S3 bucket already exists (listed): {self.bucket}")
                return True

            try:
                self.s3_client.head_bucket(Bucket=self.bucket)
                logger.info(f" S3 bucket already exists (found via head_bucket): {self.bucket}")
                return True
            except ClientError as head_err:
                code = head_err.response['Error'].get('Code')
                if code in ('404', 'NoSuchBucket', 'NotFound'):
                    try:
                        self.s3_client.create_bucket(Bucket=self.bucket)
                        logger.info(f" Created new S3 bucket: {self.bucket}")
                        return True
                    except ClientError as create_err:
                        if create_err.response['Error'].get('Code') == 'BucketAlreadyExists':
                            logger.warning(f" Bucket '{self.bucket}' already exists globally, but may not be accessible")
                            return True
                        else:
                            raise
                else:
                    raise

        except Exception as e:
            logger.error(f" Failed ensuring S3 bucket '{self.bucket}': {e}")
            return False


    def _check_s3(self) -> bool:
        """Can S3 be used now? Remembers the answer and when it was asked."""
        self._s3_checked_at = time.monotonic()
        try:
            self._ensure_s3_bucket_exists()
            self.s3_client.list_buckets()
        except Exception as e:
            logger.warning(f"  S3 not available: {e}")
            self.s3_available = False
            return False
        if not self.s3_available:
            logger.info(f" S3 client initialized successfully")
        self.s3_available = True
        return True

    def _filer_root(self) -> str:
        """The filer folder S3 also uses: /buckets/<bucket>, or the filer root without a bucket."""
        if self.bucket:
            return f"{self.filer_url}{SEAWEED_BUCKETS_FOLDER}/{self.bucket}"
        return self.filer_url

    def _legacy_filer_root(self) -> Optional[str]:
        """Where older versions wrote through the filer: /<bucket> (not visible to S3)."""
        return f"{self.filer_url}/{self.bucket}" if self.bucket else None

    def _build_filer_url(self, path: str) -> str:
        """Build Filer API URL (in the folder S3 shares)."""
        return f"{self._filer_root()}/{path.lstrip('/')}"

    def _filer_urls(self, path: str) -> List[str]:
        """The file's URL on the filer, then its URL where older versions put it."""
        urls = [self._build_filer_url(path)]
        legacy = self._legacy_filer_root()
        if legacy:
            urls.append(f"{legacy}/{path.lstrip('/')}")
        return urls

    def _use_s3(self) -> bool:
        """
        Go through S3? With STORAGE_BACKEND=s3 always (when a client exists),
        so the storage recovers on its own once the server is reachable again.
        With SeaweedFS, S3 that was not reachable is tried again at most every
        S3_RETRY_SECONDS.
        """
        if self.s3_client is None:
            return False
        if self.s3_only:
            return True
        if not self.prefer_s3:
            return False
        if not self.s3_available and time.monotonic() - self._s3_checked_at >= self.S3_RETRY_SECONDS:
            self._check_s3()
        return self.s3_available

    def list_files_s3(self, prefix: str = "") -> List[dict]:
        """List files using S3 API."""
        if not self._use_s3():
            return []
        
        try:
            logger.info(f" [S3] Listing objects in bucket '{self.bucket}' with prefix '{prefix}'")
            
            paginator = self.s3_client.get_paginator('list_objects_v2')
            page_iterator = paginator.paginate(
                Bucket=self.bucket,
                Prefix=prefix
            )
            
            files = []
            for page in page_iterator:
                if 'Contents' in page:
                    for obj in page['Contents']:
                        files.append({
                            'name': os.path.basename(obj['Key']),
                            'path': obj['Key'],
                            'size': obj['Size'],
                            'mtime': obj['LastModified'].timestamp(),
                            'url': f"{self.s3_endpoint}/{self.bucket}/{obj['Key']}"
                        })
            
            logger.info(f" [S3] Found {len(files)} objects")
            return files
            
        except Exception as e:
            logger.error(f" [S3] Error listing files: {e}")
            return []

    def find_files_recursive(self, dir_path: str = "", file_extensions: List[str] = None) -> List[dict]:
        """Find files recursively using the preferred API method."""
        logger.info(f" Starting recursive file search...")
        logger.info(f"   Method: {'S3 API' if self._use_s3() else 'Filer API'}")
        
        if self._use_s3():
            return self._find_files_recursive_s3(dir_path, file_extensions)
        else:
            return self._find_files_recursive_filer(dir_path, file_extensions)

    def _find_files_recursive_s3(self, prefix: str = "", file_extensions: List[str] = None) -> List[dict]:
        """Recursive file search using S3 API."""
        all_files = self.list_files_s3(prefix)
        
        if file_extensions is None:
            return all_files
        
        filtered_files = []
        for file_info in all_files:
            file_ext = os.path.splitext(file_info['name'])[1].lower()
            if file_ext in [ext.lower() for ext in file_extensions]:
                logger.info(f"    [S3] Found: {file_info['path']}")
                filtered_files.append(file_info)
        
        return filtered_files

    def _no_filer(self, what: str) -> bool:
        """True (and logged) when there is no filer to fall back to (STORAGE_BACKEND=s3)."""
        if self.filer_url:
            return False
        logger.error(f" [S3] {what} failed, and STORAGE_BACKEND=s3 has no filer to fall back to")
        return True

    def _find_files_recursive_filer(self, dir_path: str = "", file_extensions: List[str] = None, max_depth: int = 10) -> List[dict]:
        """Recursive file search using Filer API."""
        if self._no_filer("Listing files"):
            return []
        found_files = []
        seen_paths = set()
        
        def _scan_directory(root: str, current_path: str, depth: int = 0):
            if depth > max_depth:
                logger.warning(f"  Max depth reached at: {current_path}")
                return
            
            logger.info(f"{'  ' * depth} [FILER] Scanning: {current_path or 'root'} (depth: {depth})")
            
            url = f"{root}/{current_path.strip('/')}/?pretty=y" if current_path else f"{root}/?pretty=y"
            
            try:
                response = requests.get(url, timeout=10)
                if not response.ok:
                    return
                
                data = response.json()
                entries = data.get("Entries", [])
                
                for entry in entries or []:
                    entry_name, is_directory, file_size, mtime = _filer_entry(entry)
                    if not entry_name:
                        continue
                    
                    if current_path:
                        full_path = f"{current_path}/{entry_name}"
                    else:
                        full_path = entry_name
                    
                    if is_directory:
                        logger.info(f"{'  ' * (depth + 1)} Found directory: {entry_name}")
                        _scan_directory(root, full_path, depth + 1)
                    elif full_path in seen_paths:
                        continue
                    else:
                        seen_paths.add(full_path)
                        logger.info(f"{'  ' * (depth + 1)} Found file: {entry_name} ({file_size} bytes)")
                        
                        if file_extensions is None:
                            found_files.append({
                                "name": entry_name,
                                "path": full_path,
                                "size": file_size,
                                "mtime": mtime,
                                "url": self._build_filer_url(full_path)
                            })
                        else:
                            file_ext = os.path.splitext(entry_name)[1].lower()
                            if file_ext in [ext.lower() for ext in file_extensions]:
                                logger.info(f"{'  ' * (depth + 1)} Match found: {entry_name}")
                                found_files.append({
                                    "name": entry_name,
                                    "path": full_path,
                                    "size": file_size,
                                    "mtime": mtime,
                                    "url": self._build_filer_url(full_path)
                                })
            
            except Exception as e:
                logger.error(f" Error scanning directory {current_path}: {e}")
        
        legacy = self._legacy_filer_root()  # older uploads through the filer
        for root in [self._filer_root()] + ([legacy] if legacy else []):
            _scan_directory(root, dir_path, 0)
        return found_files

    def read_file(self, path: str) -> Optional[bytes]:
        """Read file content using the preferred API method."""
        if self._use_s3():
            return self._read_file_s3(path)
        else:
            return self._read_file_filer(path)

    def _read_file_s3(self, path: str) -> Optional[bytes]:
        """Read file using S3 API."""
        try:
            logger.info(f" [S3] Reading file: {path}")
            response = self.s3_client.get_object(Bucket=self.bucket, Key=path)
            content = response['Body'].read()
            logger.info(f" [S3] File read successfully ({len(content)} bytes)")
            return content
        except Exception as e:
            logger.error(f" [S3] Error reading file {path}: {e}")

            logger.info(f" [S3] Falling back to Filer API...")
            return self._read_file_filer(path)

    def _read_file_filer(self, path: str) -> Optional[bytes]:
        """Read file using Filer API."""
        if self._no_filer(f"Reading {path}"):
            return None
        try:
            status = None
            for url in self._filer_urls(path):
                logger.info(f" [FILER] Reading file: {url}")
                response = requests.get(url, timeout=60)
                if response.ok:
                    logger.info(f" [FILER] File read successfully ({len(response.content)} bytes)")
                    return response.content
                status = response.status_code
                if status != 404:
                    break
            logger.error(f" [FILER] Failed to read file: {status}")
            return None
        except Exception as e:
            logger.error(f" [FILER] Error reading file {path}: {e}")
            return None

    def save_file(self, path: str, content: Union[bytes, BinaryIO], content_type: str = "application/octet-stream") -> bool:
        """
        Save file using the preferred API method.

        content may be bytes or a binary file object; a file object is streamed
        instead of being read into memory (used for audio uploads).
        """
        if self._use_s3():
            return self._save_file_s3(path, content, content_type)
        else:
            return self._save_file_filer(path, content, content_type)

    def _save_file_s3(self, path: str, content: Union[bytes, BinaryIO], content_type: str) -> bool:
        """Save file using S3 API."""
        try:
            logger.info(f"📤 [S3] Saving file: {path}")
            if hasattr(content, "read"):
                # multipart for large files, streamed from the spooled upload
                self.s3_client.upload_fileobj(content, self.bucket, path, ExtraArgs={"ContentType": content_type})
            else:
                self.s3_client.put_object(Bucket=self.bucket, Key=path, Body=content, ContentType=content_type)
            logger.info(f" [S3] File saved successfully")
            return True
        except Exception as e:
            logger.error(f" [S3] Error saving file {path}: {e}")
            logger.info(f" [S3] Falling back to Filer API...")
            return self._save_file_filer(path, content, content_type)

    def _save_file_filer(self, path: str, content: Union[bytes, BinaryIO], content_type: str) -> bool:
        """Save file using Filer API."""
        if self._no_filer(f"Saving {path}"):
            return False
        try:
            if hasattr(content, "seek"):
                # A file object may be part-read by a failed S3 attempt.
                content.seek(0)
            url = self._build_filer_url(path)
            logger.info(f"📤 [FILER] Saving file: {url}")
            
            headers = {"Content-Type": content_type}
            response = requests.post(url, data=content, headers=headers, timeout=60)
            
            if response.ok:
                logger.info(f" [FILER] File saved successfully")
                return True
            else:
                logger.error(f" [FILER] Failed to save file: {response.status_code}")
                return False
        except Exception as e:
            logger.error(f" [FILER] Error saving file {path}: {e}")
            return False

    def file_exists(self, path: str) -> bool:
        """Check if file exists using the preferred API method."""
        if self._use_s3():
            return self._file_exists_s3(path)
        else:
            return self._file_exists_filer(path)

    def _file_exists_s3(self, path: str) -> bool:
        """Check if file exists using S3 API."""
        try:
            self.s3_client.head_object(Bucket=self.bucket, Key=path)
            return True
        except ClientError as e:
            if e.response['Error']['Code'] == '404':
                return False
            else:
                logger.error(f" [S3] Error checking file existence: {e}")
                return False

    def _file_exists_filer(self, path: str) -> bool:
        """Check if file exists using Filer API."""
        if self._no_filer(f"Checking {path}"):
            return False
        try:
            return any(requests.head(url, timeout=10).status_code == 200 for url in self._filer_urls(path))
        except Exception as e:
            logger.error(f" [FILER] Error checking file existence: {e}")
            return False

    def delete_file(self, path: str) -> bool:
        """
        Delete a file using the preferred API method.

        Returns True if the file is gone afterwards (deleting a missing file
        counts as success), False if the storage could not be reached.
        """
        if self._use_s3():
            return self._delete_file_s3(path)
        else:
            return self._delete_file_filer(path)

    def _delete_file_s3(self, path: str) -> bool:
        """Delete file using S3 API."""
        try:
            logger.info(f" [S3] Deleting file: {path}")
            self.s3_client.delete_object(Bucket=self.bucket, Key=path)
            return True
        except Exception as e:
            logger.error(f" [S3] Error deleting file {path}: {e}")
            logger.info(f" [S3] Falling back to Filer API...")
            return self._delete_file_filer(path)

    def _delete_file_filer(self, path: str) -> bool:
        """Delete file using Filer API."""
        if self._no_filer(f"Deleting {path}"):
            return False
        try:
            gone = True
            for url in self._filer_urls(path):  # an old copy must not survive a delete
                logger.info(f" [FILER] Deleting file: {url}")
                response = requests.delete(url, timeout=30)
                if not (response.ok or response.status_code == 404):
                    logger.error(f" [FILER] Failed to delete file: {response.status_code}")
                    gone = False
            return gone
        except Exception as e:
            logger.error(f" [FILER] Error deleting file {path}: {e}")
            return False


def test_enhanced_storage():
    """Test the enhanced storage with both APIs."""
    logger.info(" Testing Enhanced SeaweedFS Storage")
    logger.info("=" * 45)
    
    storage = SeaweedStorage()
    
    logger.info("\n Testing file listing...")
    mp3_files = storage.find_files_recursive(file_extensions=['.mp3'])
    
    if mp3_files:
        logger.info(f" Found {len(mp3_files)} MP3 files:")
        for file_info in mp3_files:
            size_mb = file_info['size'] / (1024 * 1024) if file_info['size'] > 0 else 0
            logger.info(f"    {file_info['path']} ({size_mb:.1f} MB)")
    else:
        logger.error(" No MP3 files found")


if __name__ == "__main__":
    test_enhanced_storage()
