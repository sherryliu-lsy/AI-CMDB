"""
- Using Pythong's built-in logging
- Each layer will have its own logger
- Log file: "log/cmdb_platform.log"
"""
import logging
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
LOG_DIR = PROJECT_ROOT / "logs"

LOG_DIR.mkdir(exist_ok=True)

def get_logger(name: str):
    """
    Returns a pre-configured logger that writes to both console and file.
    """
    logger = logging.getLogger(name)
    
    # Only configure if the logger doesn't already have handlers
    if not logger.handlers:
        logger.setLevel(logging.INFO)
        formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')

        # Unified log file for the whole platform
        file_handler = logging.FileHandler(LOG_DIR / "cmdb_platform.log")
        file_handler.setFormatter(formatter)

        # Terminal output
        stream_handler = logging.StreamHandler()
        stream_handler.setFormatter(formatter)

        logger.addHandler(file_handler)
        logger.addHandler(stream_handler)
        
    return logger