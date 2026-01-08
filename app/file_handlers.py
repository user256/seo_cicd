import os, json, csv, ast
from quart import Request
from lxml import html
from app.seoToolz import get_urls, crawl_from_csv, crawl_from_sitemap, crawl_from_list

from app.constants import CrawlConfig
# from app.file_handlers import extract_headers  # if not already globally imported

async def extract_urls(req: Request):
    urls = []

    file = (await req.files).get('file')
    if file:
        filename = file.filename.lower()
        if filename.endswith('.csv'):
            urls = crawl_from_csv(file)
        elif filename.endswith('.xml'):
            urls = crawl_from_sitemap(file)
        else:
            raise ValueError("Unsupported file format. Use .csv or .xml.")

    elif req.is_json:
        data = await req.get_json()
        if not isinstance(data, dict):
            raise ValueError("Invalid JSON structure.")

        if 'urls' in data:
            urls = crawl_from_list(data['urls'])

        elif 'sitemap_url' in data:
            sitemap_url = data['sitemap_url']
            result = get_urls(sitemap_url)
            urls = list(result.keys())
        else:
            raise ValueError("JSON must contain either 'urls' or 'sitemap_url'.")
    else:
        raise ValueError("No valid data found. Provide a CSV/XML file or JSON with 'urls' or 'sitemap_url'.")

    if not urls:
        raise ValueError("No valid URLs extracted.")

    return urls

async def extract_headers(req: Request) -> dict:
    raw = None

    # Extract from JSON or form data
    if req.is_json:
        json_data = await req.get_json()
        raw = json_data.get("headers", {})
    else:
        form_data = await req.form
        raw = form_data.get("headers")

    # If passed as a string (e.g., JSON or dict-like), parse it
    if isinstance(raw, str):
        try:
            return {k.title(): str(v) for k, v in json.loads(raw).items()}
        except json.JSONDecodeError:
            try:
                return {k.title(): str(v) for k, v in ast.literal_eval(raw).items()}
            except Exception:
                return {}
    elif isinstance(raw, dict):
        return {k.title(): str(v) for k, v in raw.items()}

    return {}

async def get_normalized_headers(request, default_user_agent=CrawlConfig.DEFAULT_USER_AGENT):
    raw_headers = await extract_headers(request)
    headers = {k.title(): str(v) for k, v in raw_headers.items()} if raw_headers else {}
    headers.setdefault("User-Agent", default_user_agent)
    return headers

async def extract_xpaths(req: Request):
    raw = None
    if req.is_json:
        json_data = await req.get_json()
        raw = json_data.get('xpaths', {})
    else:
        form_data = await req.form
        raw = form_data.get('xpaths')

    if isinstance(raw, str):
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            try:
                return ast.literal_eval(raw)
            except Exception:
                return {}
    elif isinstance(raw, dict):
        return raw
    return {}

async def extract_schema_types(req: Request):
    raw = None
    if req.is_json:
        json_data = await req.get_json()
        raw = json_data.get('schema_presence', [])
    else:
        form_data = await req.form
        raw = form_data.get('schema_presence')

    if isinstance(raw, str):
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            try:
                return ast.literal_eval(raw)
            except Exception:
                return []
    elif isinstance(raw, list):
        return raw
    return []