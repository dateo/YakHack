import os
import requests
from typing import Optional, List, Dict, Any, BinaryIO, Union
from urllib.parse import urlparse, urlunparse
import boto3
from botocore.config import Config
from botocore.exceptions import ClientError
from logger import logger

from config import (
    SEAWEED_FILER_URL,
    SEAWEED_BUCKET,
    SEAWEED_S3_ENDPOINT,
    SEAWEED_S3_ACCESS_KEY,
    SEAWEED_S3_SECRET_KEY,
    SEAWEED_JWT_SECRET_KEY
)


class SeaweedStorage:
    """
    Enhanced SeaweedFS storage class with both Filer API and S3 API support.
    Uses configuration imported from config.py which loads .env file.
    """
    def __init__(self, filer_url: str = None, bucket: str = None, use_s3: bool = True, prefer_s3: bool = True):
        self.filer_url = self._normalize_client_url((filer_url or SEAWEED_FILER_URL).rstrip('/'))
        self.bucket = (bucket or SEAWEED_BUCKET).strip('/')
        self.use_s3 = use_s3
        self.prefer_s3 = prefer_s3
        
        self.s3_endpoint = self._normalize_client_url(SEAWEED_S3_ENDPOINT)
        self.s3_access_key = SEAWEED_S3_ACCESS_KEY
        self.s3_secret_key = SEAWEED_S3_SECRET_KEY
        self.jwt_secret = SEAWEED_JWT_SECRET_KEY
        
        self.s3_client = None
        self.s3_available = False
        logger.info("=" * 60)
        
        if self.use_s3 and self.s3_access_key and self.s3_secret_key and self.s3_endpoint:
            try:
                self.s3_client = boto3.client(
                    's3',
                    endpoint_url=self.s3_endpoint,
                    aws_access_key_id=self.s3_access_key,
                    aws_secret_access_key=self.s3_secret_key,
                    region_name='us-east-1',
                    config=Config(
                        signature_version='s3v4',
                        s3={'addressing_style': 'path'}
                    )
                )
                self._ensure_s3_bucket_exists()
                self.s3_client.list_buckets()
                self.s3_available = True
                logger.info(f" S3 client initialized successfully")
            except Exception as e:
                logger.warning(f"  S3 client initialization failed: {e}")
                self.s3_available = False
        
        logger.info(f" [SEAWEED] Enhanced storage initialized")
        logger.info(f"   Filer URL: {self.filer_url}")
        logger.info(f"   Bucket: '{self.bucket}'")
        logger.info(f"    Configuration from config.py (.env file)")
        
        logger.info(f"    API Status:")
        logger.info(f"       Filer API: Available")
        if self.s3_available:
            logger.info(f"       S3 API:  Available")
            logger.info(f"       S3 Endpoint: {self.s3_endpoint}")
            logger.info(f"       Access Key: {self.s3_access_key}")
            logger.info(f"       Preferred Method: {'S3' if self.prefer_s3 else 'Filer'}")
        else:
            logger.error(f"       S3 API:  Unavailable")
            logger.error(f"       Will use Filer API only")
        
        if not self.filer_url:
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
            "bucket": self.bucket,
            "filer_url": self.filer_url,
            "s3_endpoint": self.s3_endpoint,
            "s3_available": self.s3_available,
            "filer_ok": False,
            "filer_auth_required": False,
            "bucket_ok": False,
            "connection_method": "s3" if self.s3_available and self.prefer_s3 else "filer",
            "errors": [],
        }

        try:
            root_url = f"{self.filer_url}/{self.bucket}/?pretty=y" if self.bucket else f"{self.filer_url}/?pretty=y"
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
                    result["s3_available"] = True
                    result["bucket_ok"] = True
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


    def _build_filer_url(self, path: str) -> str:
        """Build Filer API URL."""
        if self.bucket:
            return f"{self.filer_url}/{self.bucket}/{path.lstrip('/')}"
        else:
            return f"{self.filer_url}/{path.lstrip('/')}"

    def list_files_s3(self, prefix: str = "") -> List[dict]:
        """List files using S3 API."""
        if not self.s3_available:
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
        logger.info(f"   Method: {'S3 API' if self.s3_available and self.prefer_s3 else 'Filer API'}")
        
        if self.s3_available and self.prefer_s3:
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

    def _find_files_recursive_filer(self, dir_path: str = "", file_extensions: List[str] = None, max_depth: int = 10) -> List[dict]:
        """Recursive file search using Filer API."""
        found_files = []
        
        def _scan_directory(current_path: str, depth: int = 0):
            if depth > max_depth:
                logger.warning(f"  Max depth reached at: {current_path}")
                return
            
            logger.info(f"{'  ' * depth} [FILER] Scanning: {current_path or 'root'} (depth: {depth})")
            
            if self.bucket and current_path:
                url = f"{self.filer_url}/{self.bucket}/{current_path.strip('/')}/?pretty=y"
            elif self.bucket:
                url = f"{self.filer_url}/{self.bucket}/?pretty=y"
            elif current_path:
                url = f"{self.filer_url}/{current_path.strip('/')}/?pretty=y"
            else:
                url = f"{self.filer_url}/?pretty=y"
            
            try:
                response = requests.get(url, timeout=10)
                if not response.ok:
                    return
                
                data = response.json()
                entries = data.get("Entries", [])
                
                for entry in entries:
                    entry_name = entry.get("Name", "")
                    attributes = entry.get("Attributes", {})
                    is_directory = attributes.get("IsDirectory", False)
                    file_size = attributes.get("FileSize", 0)
                    mtime = attributes.get("Mtime", 0)
                    
                    if current_path:
                        full_path = f"{current_path}/{entry_name}"
                    else:
                        full_path = entry_name
                    
                    if is_directory:
                        logger.info(f"{'  ' * (depth + 1)} Found directory: {entry_name}")
                        _scan_directory(full_path, depth + 1)
                    else:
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
        
        _scan_directory(dir_path, 0)
        return found_files

    def read_file(self, path: str) -> Optional[bytes]:
        """Read file content using the preferred API method."""
        if self.s3_available and self.prefer_s3:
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
        try:
            url = self._build_filer_url(path)
            logger.info(f" [FILER] Reading file: {url}")
            response = requests.get(url, timeout=60)
            if response.ok:
                logger.info(f" [FILER] File read successfully ({len(response.content)} bytes)")
                return response.content
            else:
                logger.error(f" [FILER] Failed to read file: {response.status_code}")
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
        if self.s3_available and self.prefer_s3:
            return self._save_file_s3(path, content, content_type)
        else:
            return self._save_file_filer(path, content, content_type)

    def _save_file_s3(self, path: str, content: Union[bytes, BinaryIO], content_type: str) -> bool:
        """Save file using S3 API."""
        try:
            logger.info(f"📤 [S3] Saving file: {path}")
            
            self.s3_client.put_object(
                Bucket=self.bucket,
                Key=path,
                Body=content,
                ContentType=content_type
            )
            logger.info(f" [S3] File saved successfully")
            return True
        except Exception as e:
            logger.error(f" [S3] Error saving file {path}: {e}")
            logger.info(f" [S3] Falling back to Filer API...")
            return self._save_file_filer(path, content, content_type)

    def _save_file_filer(self, path: str, content: Union[bytes, BinaryIO], content_type: str) -> bool:
        """Save file using Filer API."""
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
        if self.s3_available and self.prefer_s3:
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
        try:
            url = self._build_filer_url(path)
            response = requests.head(url, timeout=10)
            return response.status_code == 200
        except Exception as e:
            logger.error(f" [FILER] Error checking file existence: {e}")
            return False

    def delete_file(self, path: str) -> bool:
        """
        Delete a file using the preferred API method.

        Returns True if the file is gone afterwards (deleting a missing file
        counts as success), False if the storage could not be reached.
        """
        if self.s3_available and self.prefer_s3:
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
        try:
            url = self._build_filer_url(path)
            logger.info(f" [FILER] Deleting file: {url}")
            response = requests.delete(url, timeout=30)
            if response.ok or response.status_code == 404:
                return True
            logger.error(f" [FILER] Failed to delete file: {response.status_code}")
            return False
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
