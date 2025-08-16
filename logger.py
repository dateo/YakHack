import logging
import json
import sys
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

logger = setup_json_logging()