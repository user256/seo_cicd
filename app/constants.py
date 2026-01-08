# app/constants.py

import os

# === Directory Structure ===
FILES_BASE_DIR = os.getenv("FILES_BASE_DIR", os.path.abspath("files"))
REPORT_DIR = os.path.join(FILES_BASE_DIR, "reports")
DB_DIR = os.path.join(FILES_BASE_DIR, "data")

os.makedirs(FILES_BASE_DIR, exist_ok=True)
os.makedirs(REPORT_DIR, exist_ok=True)
os.makedirs(DB_DIR, exist_ok=True)

# === HTTP / Crawler Settings ===
class CrawlConfig:
    DEFAULT_USER_AGENT = os.getenv("DEFAULT_USER_AGENT", "Screaming Frog Legend SEO Spider/v1.0")
    TIMEOUT = int(os.getenv("TIMEOUT", 15))             # in seconds
    MAX_RETRIES = int(os.getenv("MAX_RETRIES", 3))      # retry attempts
    WAIT_SECONDS = int(os.getenv("WAIT_SECONDS", 5))    # delay between retries

# === CSV Field Definitions ===
class CsvFields:
    BASE_EVALUATION = [
        "original_url", "final_url", "status_code",
        "crawlable", "is_indexable", "pass"
    ]

    FINAL_ERROR = ["errors"]
    XPATH = ["xpath_checks"]

    CRAWL = BASE_EVALUATION + ["has_valid_schema"] + FINAL_ERROR
    EVALUATION = BASE_EVALUATION + FINAL_ERROR + XPATH
    COMPARE = ["path", "url1", "url2", "match", "differences", "errors"]
    CRAWL_COMPARE = ["url", "differences", "pass_before", "pass_after"]
