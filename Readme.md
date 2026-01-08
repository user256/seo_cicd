# SEO Crawler & Evaluation API

A lightweight SEO crawler and evaluation tool built with Flask. It allows crawling websites, performing basic SEO audits, comparing domains, and downloading CSV reports. It supports skipping checks like `robots.txt` and `canonical`, as well as XPath-based validation.

## 📦 Features

- Crawl a domain using provided URLs or sitemaps.
- Evaluate SEO properties (title, description, H1s, canonical tags, robots directives).
- Support for XPath-based checks.
- Compare two domains for SEO parity (such as a staging domain or planned migration).
- Skip specific checks with `skip_checks`.
- JS rendering support via Selenium (optional).
- Asynchronous fetching for performance.
- CSV report generation for failed pages.

---

## 🚀 Setup

### 1. Create and activate a virtual environment

```bash
python3 -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
```

### 2. Install dependencies

```bash
pip install -r requirements.txt
```

> Note: Ensure Chrome and ChromeDriver are installed for JS rendering.

---

## ▶️ Run the Server (with Auto-Reload)

```bash
venv/bin/python run.py



venv/bin/gunicorn \
    --bind 0.0.0.0:5000 \
    --reload \
    app.sentinel:app
```





> The API will start on `http://localhost:5000`

---

## 🧪 API Usage

# 🕷️ Sentinel API: `/crawl` Endpoint Usage

This guide shows how to use the `/crawl` endpoint for crawling websites using different input types: direct URLs, CSVs, XML sitemaps, sitemap URLs, and more.

---

## ✅ 1. Crawl with Direct URL List (JSON)

```bash
curl -X POST http://localhost:5000/crawl \
  -H "Content-Type: application/json" \
  -d '{
    "domain": "https://www.example.com",
    "urls": [
      "https://www.example.com/de-at/erfahrungen/magic-red/",
      "https://www.example.com/real-money/"
    ]
  }'
```

---

## ✅ 2. Crawl URLs from a CSV File

File must contain one URL per line or a `url` column.

```bash
curl -X POST http://localhost:5000/crawl \
  -F "file=@urls.csv;type=text/csv" \
  -F "domain=https://www.example.com" \
  -F "clean=true" \
  -F "js_render=false" \
  -F "verbose=true"
```


curl -X POST http://localhost:5000/crawl   -F "file=@urls.csv;type=text/csv"   -F "domain=https://www.example.com"   -F "clean=true"   -F "js_render=false"

---

## ✅ 3. Crawl from Local XML Sitemap File

```bash
curl -X POST http://localhost:5000/crawl \
  -F "file=@sitemap.xml;type=application/xml" \
  -F "domain=https://www.example.com"
```

---

## ✅ 4. Crawl from a Sitemap URL

```bash
curl -X POST http://localhost:5000/crawl \
  -H "Content-Type: application/json" \
  -d '{
    "domain": "https://www.example.com",
    "sitemap_url": "https://www.example.com/sitemap.xml"
  }'
```

---

## ✅ 5. Crawl with Verbose Output and Skipped Checks

```bash
curl -X POST http://localhost:5000/crawl \
  -H "Content-Type: application/json" \
  -d '{
    "domain": "https://www.example.com",
    "urls": ["https://www.example.com/real-money/"],
    "verbose": true,
    "skip_checks": ["robots_txt", "canonical"]
  }'
```

---

## ⚙️ Modifiers Reference

| Key           | Type        | Description                                                                 |
|---------------|-------------|-----------------------------------------------------------------------------|
| `domain`      | string      | The base domain (must match URLs)                                           |
| `urls`        | list        | List of URLs to crawl (only for JSON body)                                  |
| `file`        | file        | Upload CSV or XML file of URLs                                              |
| `sitemaps`    | list        | List of sitemap URLs                                                        |
| `clean`       | bool/string | If `true`, resets DB tables for the domain                                  |
| `js_render`   | bool/string | Enable JavaScript rendering for pages                                       |
| `verbose`     | bool/string | If `true`, includes full evaluation and downloadable CSV                    |
| `skip_checks` | list        | List of checks to skip (e.g., `robots_txt`, `canonical`, `status`)          |
| `headers`     | dict        | Custom HTTP headers (use JSON or `-H`)                                      |
| `store`       | bool/string | If `false`, does not store crawl/eval results in DB                         |

---

## 🧪 Example with Custom Headers and Robots Check Skipped

```bash
curl -X POST http://localhost:5000/crawl \
  -H "Content-Type: application/json" \
  -H "User-Agent: Googlebot" \
  -d '{
    "domain": "https://www.example.com",
    "urls": ["https://www.example.com/page"],
    "skip_checks": ["robots_txt"],
    "store": false,
    "verbose": true
  }'
```

## 🔍 Domain Comparison API

Compare SEO performance between two domains (e.g., production vs staging). Useful during migrations or A/B SEO testing.

### ✅ Compare Two Domains for Matching URLs

This will crawl the same paths on `domain1` and `domain2`, and highlight differences.

```bash
curl -X POST http://localhost:5000/compare \
  -H "Content-Type: application/json" \
  -d '{
    "domain1": "https://www.example.com",
    "domain2": "https://master.eks-staging.corgy.net",
    "urls": [
      "https://www.example.com/es-cl/pesos-chilenos/",
      "https://www.example.com/contact",
      "https://www.example.com/real-money/"
    ]
  }'
```

### ✅ Compare Using a CSV File of URLs

Ensure the file contains a list of URLs from `domain1`.

```bash
curl -X POST http://localhost:5000/compare \
  -F "file=@urls.csv;type=text/csv" \
  -F "domain1=https://www.example.com" \
  -F "domain2=https://staging.example.com"
```

### ✅ Include Verbose Output and XPath Differences

This will add detailed info and save a downloadable CSV report.

```bash
curl -X POST http://localhost:5000/compare \
  -H "Content-Type: application/json" \
  -d '{
    "domain1": "https://www.example.com",
    "domain2": "https://staging.example.com",
    "urls": ["https://www.example.com/page1", "https://www.example.com/page2"],
    "verbose": true,
    "skip_checks": ["robots_txt", "canonical"]
  }'
```

---

## ⚙️ `/compare` Parameters

| Key            | Type        | Description                                                               |
|----------------|-------------|---------------------------------------------------------------------------|
| `domain1`      | string      | The source domain to compare from (must match provided URLs)              |
| `domain2`      | string      | The target domain to compare against                                      |
| `urls`         | list        | List of full URLs on `domain1`                                           |
| `file`         | file        | CSV file with URLs from `domain1`                                        |
| `skip_checks`  | list        | Checks to skip (`robots_txt`, `status`, `canonical`, etc.)               |
| `verbose`      | bool/string | Include full evaluation and downloadable CSV                              |
| `concurrency`  | int         | Number of URLs to fetch in parallel (default: 5)                          |

---

✅ A downloadable CSV is returned at `/download-csv/<filename>` if differences are found or `verbose=true`.


## 🔁 Crawl Compare: Detect Changes Between Two Crawls

Use `/crawl-compare` to evaluate how a site's SEO properties have changed between two crawls. Ideal for spotting regressions, newly added pages, or issues after deployments.

---

### ✅ Compare Old vs. New Crawl

Supply a new list of URLs and compare against previous crawl data for the same domain.

```bash
curl -X POST http://localhost:5000/crawl-compare \
  -H "Content-Type: application/json" \
  -d '{
    "domain": "https://www.example.com",
    "urls": [
      "https://www.example.com/real-money/",
      "https://www.example.com/slots/"
    ]
  }'
```

---

### ✅ Use a CSV File of New URLs

```bash
curl -X POST http://localhost:5000/crawl-compare \
  -F "file=@urls.csv;type=text/csv" \
  -F "domain=https://www.example.com"
```

---

### ✅ Compare with Verbose Output and Skipped Checks

```bash
curl -X POST http://localhost:5000/crawl-compare \
  -H "Content-Type: application/json" \
  -d '{
    "domain": "https://www.example.com",
    "urls": [
      "https://www.example.com/real-money/",
      "https://www.example.com/contact"
    ],
    "verbose": true,
    "skip_checks": ["canonical"]
  }'
```

---

### 🔍 What Does It Report?

- **Added URLs**: Found in the new crawl, not in the old.
- **Removed URLs**: Found in the old crawl, missing in the new.
- **Changed URLs**: Same URL but different evaluation results (pass/fail, indexability, crawlability, XPath differences).
- **CSV Report**: Downloadable summary of differences at `/download-csv/<filename>`

---

### ⚙️ `/crawl-compare` Parameters

| Key           | Type        | Description                                                             |
|----------------|-------------|-------------------------------------------------------------------------|
| `domain`      | string      | The domain being evaluated                                              |
| `urls`        | list        | New list of URLs to crawl (JSON body only)                              |
| `file`        | file        | CSV or XML file of new URLs                                             |
| `skip_checks` | list        | Checks to skip (e.g. `robots_txt`, `canonical`, etc.)                   |
| `verbose`     | bool/string | If `true`, includes full diff output and downloadable CSV               |
| `store`       | bool/string | If `false`, prevents DB storage of new crawl results                    |
| `clean`       | bool/string | If `true`, clears prior crawl data before storing                       |

---



## ⚙️ `User defined values` Parameters
environment:
  - DEFAULT_USER_AGENT=Googlebot/2.1 (+http://www.google.com/bot.html)
  - TIMEOUT=10
  - MAX_RETRIES=5
  - WAIT_SECONDS=2
