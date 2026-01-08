import os
import json
import sqlite3
import zlib
import base64
from urllib.parse import urlparse
from typing import Optional, Tuple, List, Dict


from app.seoToolz import is_crawlable, evaluate_html, run_xpath_checks
from app.constants import DB_DIR, CrawlConfig

def normalize_domain(domain: str) -> str:
    parsed = urlparse(domain)
    netloc = parsed.netloc or parsed.path
    return netloc.strip().lower().replace('.', '_')

def get_domain_db_path(domain: str) -> str:
    clean_domain = normalize_domain(domain)
    return os.path.join(DB_DIR, f"{clean_domain}.db")

def get_table_name(domain: str, suffix: str) -> str:
    return f"{normalize_domain(domain)}_{suffix}"

# === Compression Utilities ===

def compress_html(html: str) -> str:
    compressed = zlib.compress(html.encode('utf-8'))
    return base64.b64encode(compressed).decode('utf-8')


def decompress_html(html_encoded: str) -> str:
    try:
        compressed = base64.b64decode(html_encoded)
        return zlib.decompress(compressed).decode('utf-8')
    except Exception as e:
        print(f"Decompression failed: {e}")
        return html_encoded


# === Crawl DB Utilities ===
def create_db_table(domain: str, clean: bool = True) -> Tuple[str, str]:
    db_file = get_domain_db_path(domain)
    table_name = get_table_name(domain, "crawled_pages")

    print(f"[DEBUG] Creating/opening DB: {db_file}, table: {table_name}")

    print(f"[DEBUG] Trying to open SQLite DB file: {db_file}")
    conn = sqlite3.connect(db_file)
    cursor = conn.cursor()

    if clean:
        cursor.execute(f"DROP TABLE IF EXISTS {table_name}")

    cursor.execute(f"""
        CREATE TABLE IF NOT EXISTS {table_name} (
            original_url TEXT PRIMARY KEY,
            final_url TEXT,
            html_content TEXT,
            status INTEGER,
            headers TEXT,
            redirects TEXT
        )
    """)
    conn.commit()
    conn.close()
    return db_file, table_name

def save_to_db(domain: str, original_url: str, final_url: str, html_content: str,
               status: int, headers: dict, redirects: list):
    headers_json = json.dumps(headers) if isinstance(headers, dict) else headers
    redirects_json = json.dumps(redirects) if isinstance(redirects, list) else redirects
    compressed_html = compress_html(html_content)

    db_file = get_domain_db_path(domain)
    table_name = get_table_name(domain, "crawled_pages")

    conn = sqlite3.connect(db_file)
    cursor = conn.cursor()
    cursor.execute(f"""
        INSERT OR REPLACE INTO {table_name} 
        (original_url, final_url, html_content, status, headers, redirects)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (original_url, final_url, compressed_html, status, headers_json, redirects_json))
    conn.commit()
    conn.close()


# === Evaluation DB ===

def save_evaluation_to_db(domain: str, eval_result: dict):
    db_file = get_domain_db_path(domain)
    table_name = get_table_name(domain, "page_audits")

    print(f"[DEBUG] Trying to open SQLite DB file: {db_file}")
    conn = sqlite3.connect(db_file)
    cursor = conn.cursor()

    cursor.execute(f"""
        CREATE TABLE IF NOT EXISTS {table_name} (
            url TEXT PRIMARY KEY,
            final_url TEXT,
            status_code INTEGER,
            crawlable BOOLEAN,
            has_title BOOLEAN,
            has_description BOOLEAN,
            has_single_h1 BOOLEAN,
            meta_robots TEXT,
            canonical_href TEXT,
            xpath_results TEXT,
            is_indexable BOOLEAN
        )
    """)

    cursor.execute(f"""
        INSERT OR REPLACE INTO {table_name} (
            url, final_url, status_code, crawlable, 
            has_title, has_description, has_single_h1, 
            meta_robots, canonical_href, xpath_results, is_indexable
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        eval_result['original_url'],
        eval_result['final_url'],
        eval_result['status_code'],
        eval_result['crawlable'],
        eval_result['html_checks']['has_title'],
        eval_result['html_checks']['has_description'],
        eval_result['html_checks']['has_single_h1'],
        eval_result['html_checks']['meta_robots'],
        eval_result['html_checks']['canonical_href'],
        json.dumps(eval_result['xpath_checks']),
        eval_result.get('is_indexable', False)
    ))

    conn.commit()
    conn.close()


def handle_result(domain: str, result: dict, xpath_list: list):
    html = result["html"]
    original_url = result["url"]
    final_url = result["final_url"]
    status_code = result["status_code"]

    crawl_ok = is_crawlable(original_url, CrawlConfig.DEFAULT_USER_AGENT)
    html_eval = evaluate_html(html)
    xpath_eval = run_xpath_checks(html, xpath_list)

    evaluation = {
        "url": original_url,
        "final_url": final_url,
        "status_code": status_code,
        "crawlable": crawl_ok,
        "html_checks": html_eval,
        "xpath_checks": xpath_eval
    }

    save_evaluation_to_db(domain, evaluation)
    save_to_db(domain, original_url, final_url, html, status_code, {}, [])

def load_crawled_data(domain: str) -> List[Dict]:
    db_file = get_domain_db_path(domain)
    table_name = get_table_name(domain, "crawled_pages")

    if not os.path.exists(db_file):
        raise FileNotFoundError(f"DB file {db_file} not found.")

    print(f"[DEBUG] Trying to open SQLite DB file: {db_file}")
    conn = sqlite3.connect(db_file)
    cursor = conn.cursor()
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name=?", (table_name,))
    if not cursor.fetchone():
        raise FileNotFoundError(f"No crawl table '{table_name}' found in DB '{db_file}' for domain '{domain}'")

    cursor.execute(f"""
        SELECT original_url, final_url, html_content, status, headers, redirects 
        FROM {table_name}
    """)
    rows = cursor.fetchall()
    conn.close()

    return [
        {
            "original_url": row[0],
            "final_url": row[1],
            "html": decompress_html(row[2]),
            "status": row[3],
            "headers": json.loads(row[4] or '{}'),
            "redirects": json.loads(row[5] or '[]')
        } for row in rows
    ]

# === Temporary DB for Compare ===

def create_temp_compare_db(db_path: str):
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS compare_pages (
            url TEXT PRIMARY KEY,
            final_url TEXT,
            status_code INTEGER,
            html TEXT,
            headers TEXT
        )
    """)
    conn.commit()
    conn.close()


def save_page_to_temp_db(db_path: str, page: dict):
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    cursor.execute("""
        INSERT OR REPLACE INTO compare_pages 
        (url, final_url, status_code, html, headers)
        VALUES (?, ?, ?, ?, ?)
    """, (
        page.get("url"),
        page.get("final_url"),
        page.get("status_code"),
        page.get("html"),
        json.dumps(page.get("headers", {}))
    ))
    conn.commit()
    conn.close()


def load_page_from_temp_db(db_path: str, url: str) -> Optional[Dict]:
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM compare_pages WHERE url=?", (url,))
    row = cursor.fetchone()
    conn.close()

    if not row:
        return None

    return {
        "original_url": row[0],
        "final_url": row[1],
        "status": row[2],
        "html": row[3],
        "headers": json.loads(row[4] or '{}')
    }


def cleanup_temp_db(db_path: str):
    try:
        os.unlink(db_path)
    except Exception as e:
        print(f"[WARN] Failed to delete temp DB: {e}")
