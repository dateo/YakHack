from typing import Optional, List, Dict, Any
from datetime import datetime, timedelta
from collections import deque
import json
import logging
import threading
from datetime import datetime
import traceback

class JSONFormatter(logging.Formatter):
    def format(self, record):
        log_entry = {
            "timestamp": datetime.fromtimestamp(record.created).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "module": record.module,
            "filename": record.filename,
            "line_number": record.lineno,
            "function": record.funcName,
            "message": record.getMessage()
        }
        
        if record.exc_info:
            log_entry["exception"] = {
                "type": record.exc_info[0].__name__,
                "message": str(record.exc_info[1]),
                "traceback": traceback.format_exception(*record.exc_info)
            }
        
        if hasattr(record, 'extra_data'):
            log_entry["extra"] = record.extra_data
            
        return json.dumps(log_entry)

def setup_json_logging(log_file='app.json', log_level=logging.INFO):
    """
    Set up JSON logging configuration
    """
    import os
    
    log_dir = 'logs'
    if not os.path.exists(log_dir):
        os.makedirs(log_dir)
    
    log_file_path = os.path.join(log_dir, log_file)
    
    json_formatter = JSONFormatter()
    
    file_handler = logging.FileHandler(log_file_path)
    file_handler.setFormatter(json_formatter)
    
    console_formatter = logging.Formatter(
        '%(asctime)s - %(levelname)s - %(filename)s:%(lineno)d - %(message)s'
    )
    console_handler = logging.StreamHandler()
    console_handler.setFormatter(console_formatter)
    
    root_logger = logging.getLogger()
    root_logger.setLevel(log_level)
    root_logger.addHandler(file_handler)
    root_logger.addHandler(console_handler) 
    
    return root_logger


class LogManager:
    def __init__(self, max_logs: int = 10000):
        self.logs = deque(maxlen=max_logs)
        self.lock = threading.RLock()
        self._log_file_path = None
        self._file_position = 0
        
    def add_log(self, log_entry: dict):
        """Add a new log entry thread-safely"""
        with self.lock:
            log_entry['id'] = len(self.logs) + 1
            log_entry['server_timestamp'] = datetime.now().isoformat()
            self.logs.append(log_entry)
    
    def get_logs(self, limit: int = 100, offset: int = 0, 
                 level: Optional[str] = None, 
                 start_time: Optional[datetime] = None,
                 end_time: Optional[datetime] = None,
                 search: Optional[str] = None) -> tuple[List[dict], int]:
        """Get filtered logs with pagination"""
        with self.lock:
            logs_list = list(self.logs)
        
        # Apply filters
        filtered_logs = logs_list
        
        if level:
            filtered_logs = [log for log in filtered_logs 
                           if log.get('level', '').upper() == level.upper()]
        
        if start_time:
            filtered_logs = [log for log in filtered_logs 
                           if self._parse_timestamp(log.get('timestamp')) >= start_time]
        
        if end_time:
            filtered_logs = [log for log in filtered_logs 
                           if self._parse_timestamp(log.get('timestamp')) <= end_time]
        
        if search:
            search_lower = search.lower()
            filtered_logs = [log for log in filtered_logs 
                           if search_lower in log.get('message', '').lower() or 
                              search_lower in log.get('filename', '').lower()]
        
        total_count = len(filtered_logs)
        
        # Apply pagination
        end_idx = len(filtered_logs) - offset
        start_idx = max(0, end_idx - limit)
        paginated_logs = filtered_logs[start_idx:end_idx] if end_idx > 0 else []
        
        # Return most recent first
        paginated_logs.reverse()
        
        return paginated_logs, total_count
    
    def get_recent_logs_since(self, since_id: int) -> List[dict]:
        """Get logs since a specific ID for streaming"""
        with self.lock:
            return [log for log in self.logs if log.get('id', 0) > since_id]
    
    def _parse_timestamp(self, timestamp_str: str) -> datetime:
        """Parse timestamp string to datetime"""
        if not timestamp_str:
            return datetime.min
        try:
            if 'T' in timestamp_str:
                return datetime.fromisoformat(timestamp_str.replace('Z', '+00:00'))
            else:
                return datetime.strptime(timestamp_str, '%Y-%m-%d %H:%M:%S')
        except:
            return datetime.min
    
    def load_from_file(self, file_path: str, max_lines: int = 1000):
        """Load recent logs from JSON log file"""
        if not os.path.exists(file_path):
            return
        
        try:
            with open(file_path, 'r') as f:
                lines = f.readlines()
                # Get last max_lines
                recent_lines = lines[-max_lines:] if len(lines) > max_lines else lines
                
                for line in recent_lines:
                    line = line.strip()
                    if line:
                        try:
                            log_entry = json.loads(line)
                            self.add_log(log_entry)
                        except json.JSONDecodeError:
                            continue
        except Exception as e:
            logging.error(f"Failed to load logs from file: {str(e)}")

log_manager = LogManager()

class APILogHandler(logging.Handler):
    def __init__(self, log_manager: LogManager):
        super().__init__()
        self.log_manager = log_manager
    
    def emit(self, record):
        try:
            log_entry = {
                'timestamp': datetime.fromtimestamp(record.created).isoformat(),
                'level': record.levelname,
                'logger': record.name,
                'filename': record.filename,
                'line_number': record.lineno,
                'function': record.funcName,
                'message': record.getMessage(),
                'module': getattr(record, 'module', ''),
                'process_id': record.process,
                'thread_id': record.thread
            }
            
            if record.exc_info:
                import traceback
                log_entry['exception'] = {
                    'type': record.exc_info[0].__name__,
                    'message': str(record.exc_info[1]),
                    'traceback': traceback.format_exception(*record.exc_info)
                }
            
            self.log_manager.add_log(log_entry)
        except Exception:
            pass


logger = setup_json_logging()