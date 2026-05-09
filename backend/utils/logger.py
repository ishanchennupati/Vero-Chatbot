import logging
import time
import json
import os

# -------------------------------
# 🧾 LOGGING
# -------------------------------
logger = logging.getLogger("chatbot")
logger.setLevel(logging.DEBUG)

formatter = logging.Formatter("%(asctime)s - %(levelname)s - %(message)s")

CURRENT_FILE = os.path.abspath(__file__)
BACKEND_DIR = os.path.dirname(os.path.dirname(CURRENT_FILE))   # backend/
PROJECT_ROOT = os.path.dirname(BACKEND_DIR)                    # project/

LOG_PATH = os.path.join(PROJECT_ROOT, "chatbot.log")

file_handler = logging.FileHandler(LOG_PATH)
console_handler = logging.StreamHandler()

file_handler.setFormatter(formatter)
console_handler.setFormatter(formatter)

logger.addHandler(file_handler)
logger.addHandler(console_handler)

def log_event(event, request_id, start_time=None, **kwargs):
    log_data = {
        "event": event,
        "request_id": request_id,
        **kwargs
    }

    if start_time is not None:
        log_data["time_ms"] = int((time.time() - start_time) * 1000)

    logger.info(json.dumps(log_data))
