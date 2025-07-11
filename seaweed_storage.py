import os
import json
import requests
from typing import Optional, List
import boto3
from botocore.config import Config
from botocore.exceptions import ClientError, NoCredentialsError

# Import configuration from config.py (which loads .env file)
from config import (
    SEAWEED_FILER_URL,
    SEAWEED_BUCKET,
    SEAWEED_MASTER_URL,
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
        # Use config.py imports with optional overrides
        self.filer_url = (filer_url or SEAWEED_FILER_URL).rstrip('/')
        self.bucket = (bucket or SEAWEED_BUCKET).strip('/')
        self.use_s3 = use_s3
        self.prefer_s3 = prefer_s3
        
        # S3 configuration
        self.s3_endpoint = SEAWEED_S3_ENDPOINT
        self.s3_access_key = SEAWEED_S3_ACCESS_KEY
        self.s3_secret_key = SEAWEED_S3_SECRET_KEY
        self.jwt_secret = SEAWEED_JWT_SECRET_KEY
        
        # Initialize S3 client if credentials are available
        self.s3_client = None
        self.s3_available = False
        print("=" * 60)
        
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
                # Test S3 connection
                self.s3_client.list_buckets()
                self.s3_available = True
                print(f"✅ S3 client initialized successfully")
            except Exception as e:
                print(f"⚠️  S3 client initialization failed: {e}")
                self.s3_available = False
        
        print(f"🌊 [SEAWEED] Enhanced storage initialized")
        print(f"   Filer URL: {self.filer_url}")
        print(f"   Bucket: '{self.bucket}'")
        print(f"   📄 Configuration from config.py (.env file)")
        
        # Show API availability
        print(f"   🔌 API Status:")
        print(f"       Filer API: Available")
        if self.s3_available:
            print(f"       S3 API: ✅ Available")
            print(f"       S3 Endpoint: {self.s3_endpoint}")
            print(f"       Access Key: {self.s3_access_key}")
            print(f"       Preferred Method: {'S3' if self.prefer_s3 else 'Filer'}")
        else:
            print(f"       S3 API: ❌ Unavailable")
            print(f"       Will use Filer API only")
        
        # Validate configuration
        if not self.filer_url:
            raise ValueError("SEAWEED_FILER_URL not configured in .env file")
        if not self.bucket:
            raise ValueError("SEAWEED_BUCKET not configured in .env file")

    def _ensure_s3_bucket_exists(self) -> bool:
        """Ensure the S3 bucket exists, create if it doesn't."""
        if not self.s3_available:
            return False
        
        try:
            self.s3_client.head_bucket(Bucket=self.bucket)
            return True
        except ClientError as e:
            if e.response['Error']['Code'] == '404':
                try:
                    self.s3_client.create_bucket(Bucket=self.bucket)
                    print(f"✅ Created S3 bucket: {self.bucket}")
                    return True
                except Exception as create_error:
                    print(f"❌ Failed to create S3 bucket: {create_error}")
                    return False
            else:
                print(f"❌ S3 bucket check failed: {e}")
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
            print(f"🔍 [S3] Listing objects in bucket '{self.bucket}' with prefix '{prefix}'")
            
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
            
            print(f"📋 [S3] Found {len(files)} objects")
            return files
            
        except Exception as e:
            print(f"❌ [S3] Error listing files: {e}")
            return []

    def list_files_filer(self, dir_path: str = "") -> List[dict]:
        """List files using Filer API."""
        if self.bucket and dir_path:
            url = f"{self.filer_url}/{self.bucket}/{dir_path.strip('/')}/?pretty=y"
        elif self.bucket:
            url = f"{self.filer_url}/{self.bucket}/?pretty=y"
        elif dir_path:
            url = f"{self.filer_url}/{dir_path.strip('/')}/?pretty=y"
        else:
            url = f"{self.filer_url}/?pretty=y"
        
        print(f"🔍 [FILER] Checking URL: {url}")
        
        try:
            response = requests.get(url, timeout=10)
            print(f"📡 [FILER] Response status: {response.status_code}")
            
            if not response.ok:
                print(f"❌ [FILER] Request failed: {response.status_code}")
                return []
            
            data = response.json()
            entries = data.get("Entries", [])
            
            files = []
            for entry in entries:
                if not entry.get("Attributes", {}).get("IsDirectory", False):
                    files.append({
                        'name': entry.get("Name", ""),
                        'path': entry.get("Name", ""),
                        'size': entry.get("Attributes", {}).get("FileSize", 0),
                        'mtime': entry.get("Attributes", {}).get("Mtime", 0),
                        'url': self._build_filer_url(entry.get("Name", ""))
                    })
            
            print(f"📋 [FILER] Found {len(files)} files")
            return files
            
        except Exception as e:
            print(f"❌ [FILER] Error listing files: {e}")
            return []

    def find_files_recursive(self, dir_path: str = "", file_extensions: List[str] = None) -> List[dict]:
        """Find files recursively using the preferred API method."""
        print(f"🔍 Starting recursive file search...")
        print(f"   Method: {'S3 API' if self.s3_available and self.prefer_s3 else 'Filer API'}")
        
        if self.s3_available and self.prefer_s3:
            # Use S3 API for recursive search
            return self._find_files_recursive_s3(dir_path, file_extensions)
        else:
            # Use Filer API for recursive search
            return self._find_files_recursive_filer(dir_path, file_extensions)

    def _find_files_recursive_s3(self, prefix: str = "", file_extensions: List[str] = None) -> List[dict]:
        """Recursive file search using S3 API."""
        all_files = self.list_files_s3(prefix)
        
        if file_extensions is None:
            return all_files
        
        # Filter by extensions
        filtered_files = []
        for file_info in all_files:
            file_ext = os.path.splitext(file_info['name'])[1].lower()
            if file_ext in [ext.lower() for ext in file_extensions]:
                print(f"   ✅ [S3] Found: {file_info['path']}")
                filtered_files.append(file_info)
        
        return filtered_files

    def _find_files_recursive_filer(self, dir_path: str = "", file_extensions: List[str] = None, max_depth: int = 10) -> List[dict]:
        """Recursive file search using Filer API."""
        found_files = []
        
        def _scan_directory(current_path: str, depth: int = 0):
            if depth > max_depth:
                print(f"⚠️  Max depth reached at: {current_path}")
                return
            
            print(f"{'  ' * depth}📁 [FILER] Scanning: {current_path or 'root'} (depth: {depth})")
            
            # Get directory listing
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
                        print(f"{'  ' * (depth + 1)}📁 Found directory: {entry_name}")
                        _scan_directory(full_path, depth + 1)
                    else:
                        print(f"{'  ' * (depth + 1)}📄 Found file: {entry_name} ({file_size} bytes)")
                        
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
                                print(f"{'  ' * (depth + 1)}✅ Match found: {entry_name}")
                                found_files.append({
                                    "name": entry_name,
                                    "path": full_path,
                                    "size": file_size,
                                    "mtime": mtime,
                                    "url": self._build_filer_url(full_path)
                                })
            
            except Exception as e:
                print(f"❌ Error scanning directory {current_path}: {e}")
        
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
            print(f"📥 [S3] Reading file: {path}")
            response = self.s3_client.get_object(Bucket=self.bucket, Key=path)
            content = response['Body'].read()
            print(f"✅ [S3] File read successfully ({len(content)} bytes)")
            return content
        except Exception as e:
            print(f"❌ [S3] Error reading file {path}: {e}")
            # Fallback to Filer API
            print(f"🔄 [S3] Falling back to Filer API...")
            return self._read_file_filer(path)

    def _read_file_filer(self, path: str) -> Optional[bytes]:
        """Read file using Filer API."""
        try:
            url = self._build_filer_url(path)
            print(f"📥 [FILER] Reading file: {url}")
            response = requests.get(url, timeout=60)
            if response.ok:
                print(f"✅ [FILER] File read successfully ({len(response.content)} bytes)")
                return response.content
            else:
                print(f"❌ [FILER] Failed to read file: {response.status_code}")
                return None
        except Exception as e:
            print(f"❌ [FILER] Error reading file {path}: {e}")
            return None

    def save_file(self, path: str, content: bytes, content_type: str = "application/octet-stream") -> bool:
        """Save file using the preferred API method."""
        if self.s3_available and self.prefer_s3:
            return self._save_file_s3(path, content, content_type)
        else:
            return self._save_file_filer(path, content, content_type)

    def _save_file_s3(self, path: str, content: bytes, content_type: str) -> bool:
        """Save file using S3 API."""
        try:
            print(f"📤 [S3] Saving file: {path}")
            
            # Ensure bucket exists
            self._ensure_s3_bucket_exists()
            
            self.s3_client.put_object(
                Bucket=self.bucket,
                Key=path,
                Body=content,
                ContentType=content_type
            )
            print(f"✅ [S3] File saved successfully")
            return True
        except Exception as e:
            print(f"❌ [S3] Error saving file {path}: {e}")
            # Fallback to Filer API
            print(f"🔄 [S3] Falling back to Filer API...")
            return self._save_file_filer(path, content, content_type)

    def _save_file_filer(self, path: str, content: bytes, content_type: str) -> bool:
        """Save file using Filer API."""
        try:
            url = self._build_filer_url(path)
            print(f"📤 [FILER] Saving file: {url}")
            
            headers = {"Content-Type": content_type}
            response = requests.post(url, data=content, headers=headers, timeout=60)
            
            if response.ok:
                print(f"✅ [FILER] File saved successfully")
                return True
            else:
                print(f"❌ [FILER] Failed to save file: {response.status_code}")
                return False
        except Exception as e:
            print(f"❌ [FILER] Error saving file {path}: {e}")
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
                print(f"❌ [S3] Error checking file existence: {e}")
                return False

    def _file_exists_filer(self, path: str) -> bool:
        """Check if file exists using Filer API."""
        try:
            url = self._build_filer_url(path)
            response = requests.head(url, timeout=10)
            return response.status_code == 200
        except Exception as e:
            print(f"❌ [FILER] Error checking file existence: {e}")
            return False

    def save_json(self, path: str, data: dict) -> bool:
        """Save JSON data."""
        return self.save_file(path, json.dumps(data, indent=2).encode("utf-8"), "application/json")

    def save_file_from_path(self, local_file_path: str, dest_path: str, content_type: Optional[str] = None) -> bool:
        """Save file from local path."""
        try:
            with open(local_file_path, "rb") as f:
                data = f.read()
            if content_type is None:
                ext = os.path.splitext(local_file_path)[-1]
                content_type = {
                    ".txt": "text/plain",
                    ".json": "application/json", 
                    ".mp3": "audio/mpeg",
                    ".wav": "audio/wav"
                }.get(ext, "application/octet-stream")
            return self.save_file(dest_path, data, content_type)
        except Exception as e:
            print(f"❌ Error uploading file from {local_file_path}: {e}")
            return False

    def get_file_url(self, path: str) -> str:
        """Get public URL for a file."""
        if self.s3_available and self.prefer_s3:
            return f"{self.s3_endpoint}/{self.bucket}/{path}"
        else:
            return self._build_filer_url(path)

    def create_directory(self, dir_path: str):
        """Create directory (Filer API only)."""
        full_path = self._build_filer_url(dir_path.strip('/') + "/.init")
        try:
            response = requests.post(full_path, data=b"init")
            if response.ok:
                requests.delete(full_path)
        except Exception as e:
            print(f"❌ Error creating directory {dir_path}: {e}")


# Test function
def test_enhanced_storage():
    """Test the enhanced storage with both APIs."""
    print("🧪 Testing Enhanced SeaweedFS Storage")
    print("=" * 45)
    
    # Test enhanced storage
    storage = SeaweedStorage()
    
    # Test file listing
    print("\n🔍 Testing file listing...")
    mp3_files = storage.find_files_recursive(file_extensions=['.mp3'])
    
    if mp3_files:
        print(f"✅ Found {len(mp3_files)} MP3 files:")
        for file_info in mp3_files:
            size_mb = file_info['size'] / (1024 * 1024) if file_info['size'] > 0 else 0
            print(f"   📄 {file_info['path']} ({size_mb:.1f} MB)")
    else:
        print("❌ No MP3 files found")


if __name__ == "__main__":
    test_enhanced_storage()