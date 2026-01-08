import os, csv, json, time, zlib, base64, sqlite3, configparser, requests, extruct

import aiohttp, asyncio
from bs4 import BeautifulSoup as bs
from urllib.parse import urlparse
import urllib.robotparser

from lxml import etree, html
from selenium import webdriver
from selenium.webdriver.chrome.options import Options

from app.constants import CrawlConfig
robots_cache = {}

def fetch_sitemap(url: str, user_agent: str = CrawlConfig.DEFAULT_USER_AGENT, 
                  max_retries: int = CrawlConfig.MAX_RETRIES, wait_seconds: int = CrawlConfig.WAIT_SECONDS):
    headers = {'User-Agent': user_agent}
    retries = 0
    while retries < max_retries:
        try:
            response = requests.get(url, headers=headers, timeout=CrawlConfig.TIMEOUT)
            response.raise_for_status()
            sitemap_content = bs(response.content, 'xml')
            return sitemap_content
        except requests.exceptions.ReadTimeout:
            print(f"Timeout fetching {url}. Retrying {retries+1}/{max_retries}...")
            time.sleep(wait_seconds)
            retries += 1
        except requests.exceptions.RequestException as e:
            print(f"Error fetching {url}: {e}")
            return None
    print(f"Failed to fetch {url} after {max_retries} retries.")
    return None

def process_sitemap(url: str, user_agent: str = CrawlConfig.DEFAULT_USER_AGENT):
    sitemap_content = fetch_sitemap(url, user_agent=user_agent)
    if sitemap_content is None:
        return [], {}

    sitemap_tags = sitemap_content.find_all("sitemap")
    url_tags = sitemap_content.find_all("url")

    if sitemap_tags:
        sitemap_indexes = [tag.find("loc").text for tag in sitemap_tags if tag.find("loc")]
        return sitemap_indexes, {}
    elif url_tags:
        urls_dict = {}
        for url_element in url_tags:
            loc_tag = url_element.find("loc")
            if not loc_tag:
                continue
            url_value = loc_tag.text
            hreflangs = [link.get('hreflang') for link in url_element.find_all('xhtml:link')]
            hrefs = [link.get('href') for link in url_element.find_all('xhtml:link')]
            urls_dict[url_value] = {'hreflangs': hreflangs, 'hrefs': hrefs}
        return [], urls_dict
    else:
        return [], {}

def get_sitemaps_from_robots(site_url: str, user_agent: str = CrawlConfig.DEFAULT_USER_AGENT):
    robots_url = f"{site_url.rstrip('/')}/robots.txt"
    headers = {'User-Agent': user_agent}
    try:
        response = requests.get(robots_url, headers=headers, timeout=CrawlConfig.TIMEOUT)
        response.raise_for_status()
        sitemaps = [line.split(":", 1)[1].strip()
                    for line in response.text.splitlines() 
                    if line.lower().startswith("sitemap:")]
        return sitemaps
    except requests.exceptions.RequestException as e:
        print(f"Error fetching {robots_url}: {e}")
        return []


def evaluate_html(html):
    soup = bs(html, 'lxml')
    title = soup.title.string.strip() if soup.title and soup.title.string else ""
    meta_description = soup.find("meta", attrs={"name": "description"})
    meta_robots = soup.find("meta", attrs={"name": "robots"})
    canonical = soup.find("link", rel="canonical")
    viewport = soup.find("meta", attrs={"name": "viewport"})
    structured_data = soup.find("script", type="application/ld+json")
    h1_tags = soup.find_all("h1")
    images = soup.find_all("img")

    return {
        "has_title": bool(title),
        "title_length": len(title),
        "has_description": bool(meta_description),
        "description_length": len(meta_description.get("content", "")) if meta_description else 0,
        "has_single_h1": len(h1_tags) == 1,
        "meta_robots": meta_robots["content"] if meta_robots and meta_robots.has_attr("content") else "",
        "canonical_href": canonical["href"] if canonical and canonical.has_attr("href") else "",
        "lang": soup.html.get("lang") if soup.html else "",
        "has_viewport": bool(viewport),
        "has_structured_data": bool(structured_data),
        "missing_image_alts": sum(1 for img in images if not img.get("alt")),
        "dom_node_count": len(soup.find_all())
    }

def run_xpath_checks(html_content, xpath_list):
    try:
        tree = etree.HTML(html_content)
        results = {}
        for xp in xpath_list:
            matches = tree.xpath(xp)
            rendered_matches = [
                etree.tostring(m, encoding='unicode', pretty_print=True).strip()
                if isinstance(m, etree._Element) else str(m)
                for m in matches
            ]
            results[xp] = rendered_matches
        return results
    except Exception as e:
        return {xp: [f"Error: {e}"] for xp in xpath_list}

async def fetch_url(session, url):
    print(f"[TRACE] fetch_url called with: {url}")
    try:
        async with session.get(url, timeout=CrawlConfig.TIMEOUT) as response:
            text = await response.text()
            return {
                "url": url,
                "final_url": str(response.url),
                "status_code": response.status,
                "headers": dict(response.headers),
                "html": text
            }
    except Exception as e:
        print(f"Failed to fetch {url}: {e}")
        return {
            "url": url,
            "final_url": url,
            "status_code": None,
            "headers": {},
            "html": ""
        }

async def fetch_all(urls, headers):
    connector = aiohttp.TCPConnector(limit_per_host=10)
    async with aiohttp.ClientSession(headers=headers, connector=connector) as session:
        tasks = [fetch_url(session, url) for url in urls]
        return await asyncio.gather(*tasks)

async def crawl_urls_async(urls, headers, chunk_size=20):
    all_results = []
    total = len(urls)

    for i in range(0, total, chunk_size):
        chunk = urls[i:i + chunk_size]
        print(f"Fetching chunk {(i // chunk_size) + 1} ({i + len(chunk)} of {total})")
        try:
            results = await fetch_all(chunk, headers)
        except Exception as e:
            print(f"[ERROR] Async crawl failed on chunk {(i // chunk_size) + 1}: {e}")
            results = [{"url": url, "final_url": url, "status_code": None, "headers": {}, "html": ""} for url in chunk]

        all_results.extend(results)

    return all_results

def normalize_domain(domain_str: str) -> str:
    """
    Normalize a domain string by extracting the netloc and 
    sanitizing it for use in filenames or table names.
    """
    parsed = urlparse(domain_str)
    domain = parsed.netloc or parsed.path  # fallback for raw domains without scheme
    return domain.lower().replace('.', '_').replace('-', '_')

def fetch_with_selenium(url, headers):
    options = Options()
    options.headless = True
    options.add_argument("--window-size=1920,1080")
    ua = headers.get("User-Agent", CrawlConfig.DEFAULT_USER_AGENT)
    options.add_argument(f"user-agent={ua}")
    driver = webdriver.Chrome(options=options)
    try:
        driver.get(url)
        return {
            "status_code": 200,
            "final_url": driver.current_url,
            "headers": {},
            "html": driver.page_source,
            "redirects": []
        }
    except Exception as e:
        print(f"Selenium failed for {url}: {e}")
        return {
            "status_code": None,
            "final_url": url,
            "headers": {},
            "html": "",
            "redirects": []
        }
    finally:
        driver.quit()

async def fetch_page(url, headers=None, js_render=False):
    headers = headers or {'User-Agent': CrawlConfig.DEFAULT_USER_AGENT}
    if not js_render:
        async with aiohttp.ClientSession(headers=headers) as session:
            try:
                async with session.get(url, timeout=CrawlConfig.TIMEOUT) as response:
                    return {
                        "status_code": response.status,
                        "final_url": str(response.url),
                        "headers": dict(response.headers),
                        "html": await response.text(),
                        "redirects": []
                    }
            except Exception as e:
                print(f"Request failed for {url} - {repr(e)}")
                return {
                    "status_code": None,
                    "final_url": url,
                    "headers": {},
                    "html": "",
                    "redirects": []
                }
    else:
        return fetch_with_selenium(url, headers)

def is_crawlable(url, user_agent='Screaming Frog Legend SEO Spider/v1.0'):
    parsed = urlparse(url)
    domain = parsed.netloc
    robots_url = f"{parsed.scheme}://{domain}/robots.txt"

    if domain in robots_cache:
        rp = robots_cache[domain]
    else:
        rp = urllib.robotparser.RobotFileParser()
        try:
            response = requests.get(robots_url, headers={'User-Agent': user_agent}, timeout=10)
            if response.status_code >= 500:
                print(f"[robots.txt] Server error {response.status_code} for {robots_url}, assuming crawl allowed")
                robots_cache[domain] = None  # Mark as fallback allowed
                return True
            response.raise_for_status()
            rp.parse(response.text.splitlines())
            robots_cache[domain] = rp
        except Exception as e:
            print(f"[robots.txt] Error checking crawlability for {url}: {e}")
            robots_cache[domain] = None  # fallback or unknown
            return True

    # Use cached parser
    if robots_cache[domain] is None:
        return True
    return robots_cache[domain].can_fetch(user_agent, url)

def get_urls(site_url: str, user_agent: str = CrawlConfig.DEFAULT_USER_AGENT) -> dict:
    """
    Given a site URL, returns a dictionary where each key is a URL extracted from the site's sitemaps 
    with its associated 'hreflangs' and 'hrefs' lists.
    
    This function determines whether the provided site_url is a direct XML sitemap (contains '.xml')
    or a root domain. In the former case, it starts with that sitemap. Otherwise, it extracts the list 
    of sitemaps from the site's robots.txt file. In both cases, it uses crawl_sitemaps_list to process 
    the sitemaps recursively.
    """
    if '.xml' in site_url:
        initial_sitemaps = [site_url]
    else:
        initial_sitemaps = get_sitemaps_from_robots(site_url, user_agent=user_agent)
    return crawl_sitemaps_list(initial_sitemaps, user_agent=user_agent)

## Helper function to parse a CSV file containing URLs
def crawl_from_csv(file):
    """Parse the CSV file containing URLs."""
    valid_urls = []

    # Decode the file if it’s in bytes mode (as Flask uploads are)
    decoded_file = file.stream.read().decode('utf-8').splitlines()
    reader = csv.reader(decoded_file)

    try:
        next(reader)  # Skip the header
    except StopIteration:
        return []

    for row in reader:
        if not row:
            continue
        url = row[0].strip()
        if url.startswith("http"):
            valid_urls.append(url)

    return valid_urls

def crawl_sitemaps_list(sitemaps: list, user_agent: str = CrawlConfig.DEFAULT_USER_AGENT) -> dict:
    """
    Recursively crawls a list of sitemap URLs, handling sitemap indexes and extracting URLs.
    """
    crawled = set()
    urls = {}
    while sitemaps:
        current_sitemap = sitemaps.pop()
        if current_sitemap in crawled:
            continue
        nested_indexes, new_urls = process_sitemap(current_sitemap, user_agent=user_agent)
        urls.update(new_urls)
        if nested_indexes:
            sitemaps.extend(nested_indexes)
        crawled.add(current_sitemap)
        print(f"Processed: {current_sitemap}, total URLs so far: {len(urls)}")
    return urls

# Helper function to parse an XML sitemap and extract URLs
def crawl_from_sitemap(file):
    """Parse the XML sitemap and extract URLs."""
    sitemap = html.parse(file)
    urls = sitemap.xpath('//url/loc/text()')
    return urls

# Helper function to crawl URLs from a user-provided list
def crawl_from_list(url_list):
    """Parse a list of URLs provided by the user."""
    return [url.strip() for url in url_list if url.strip().startswith("http")]

def extract_structured_data(html_content: str, base_url: str) -> list:
    try:
        data = extruct.extract(
            html_content,
            base_url=base_url,
            syntaxes=["json-ld", "microdata", "rdfa"],
            uniform=True
        )
        results = []
        for syntax, blocks in data.items():
            for entry in blocks:
                results.append({
                    "syntax": syntax,
                    "valid": isinstance(entry, dict) and "@type" in entry,
                    "type": entry.get("@type"),
                    "context": entry.get("@context"),
                    "data": entry
                })
        return results
    except Exception as e:
        return [{"syntax": "unknown", "valid": False, "error": str(e)}]



__all__ = [
    "get_urls", "is_crawlable", "evaluate_html", "run_xpath_checks",
    "fetch_page", "crawl_urls_async",
    "crawl_from_csv", "crawl_from_list", "crawl_from_sitemap"
]