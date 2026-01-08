
# 🧪 SEO Test Suite Instructions — `johnfegan.org`

This document explains how to test each subdomain under `johnfegan.org` using your SEO evaluation API. Each subdomain is designed to trigger or pass specific checks.

---

## 1. `noindex.johnfegan.org`

**Goal**: Test pages blocked via `robots.txt`, `meta robots` and `X-Robots-Tag`, `meta canonical` and `X-Canonical` HTTP header.

### CURL Example:
```bash
curl -X POST http://localhost:5000/crawl \
  -H "Content-Type: application/json" \
  -d '{
    "domain": "https://johnfegan.org",
    "sitemap_url": "https://noindex.johnfegan.org/sitemap.xml",
    "verbose": true
  }'
```

## 2. pass.johnfegan.org
**Goal**: Evaluate other "sites" and compare against a master list

# blockedrobots vs original
### CURL Example:
```bash
curl -X POST http://localhost:5000/compare \
  -H "Content-Type: application/json" \
  -d '{
    "domain1": "https://pass.johnfegan.org",
    "domain2": "https://pass.johnfegan.org/blockedrobots",
    "sitemap_url": "https://pass.johnfegan.org/sitemap.xml",
    "verbose": true
  }'

curl -X POST http://localhost:5000/compare \
  -H "Content-Type: application/json" \
  -d '{
    "domain1": "https://pass.johnfegan.org",
    "domain2": "https://pass.johnfegan.org/blockedrobots",
    "sitemap_url": "https://pass.johnfegan.org/sitemap.xml",
    "skip_checks": ["robots_txt"],
    "verbose": true
  }'
```

# canonical vs original
```bash
curl -X POST http://localhost:5000/compare \
  -H "Content-Type: application/json" \
  -d '{
    "domain1": "https://pass.johnfegan.org",
    "domain2": "https://pass.johnfegan.org/canonical",
    "sitemap_url": "https://pass.johnfegan.org/sitemap.xml",
    "verbose": true
  }'

curl -X POST http://localhost:5000/compare \
  -H "Content-Type: application/json" \
  -d '{
    "domain1": "https://pass.johnfegan.org",
    "domain2": "https://pass.johnfegan.org/canonical",
    "sitemap_url": "https://pass.johnfegan.org/sitemap.xml",
    "skip_checks": ["canonical"],
    "verbose": true
  }'
```

# x-canonical vs original
```bash
curl -X POST http://localhost:5000/compare \
  -H "Content-Type: application/json" \
  -d '{
    "domain1": "https://pass.johnfegan.org",
    "domain2": "https://pass.johnfegan.org/x-canonical",
    "sitemap_url": "https://pass.johnfegan.org/sitemap.xml",
    "verbose": true
  }'

curl -X POST http://localhost:5000/compare \
  -H "Content-Type: application/json" \
  -d '{
    "domain1": "https://pass.johnfegan.org",
    "domain2": "https://pass.johnfegan.org/x-canonical",
    "sitemap_url": "https://pass.johnfegan.org/sitemap.xml",
    "skip_checks": ["canonical"],
    "verbose": true
  }'
```

# robots-meta vs original
```bash
curl -X POST http://localhost:5000/compare \
  -H "Content-Type: application/json" \
  -d '{
    "domain1": "https://pass.johnfegan.org",
    "domain2": "https://pass.johnfegan.org/robots-meta",
    "sitemap_url": "https://pass.johnfegan.org/sitemap.xml",
    "verbose": true
  }'

curl -X POST http://localhost:5000/compare \
  -H "Content-Type: application/json" \
  -d '{
    "domain1": "https://pass.johnfegan.org",
    "domain2": "https://pass.johnfegan.org/robots-meta",
    "sitemap_url": "https://pass.johnfegan.org/sitemap.xml",
    "skip_checks": ["robots_meta"],
    "verbose": true
  }'
```

# x-robots vs original
```bash
curl -X POST http://localhost:5000/compare \
  -H "Content-Type: application/json" \
  -d '{
    "domain1": "https://pass.johnfegan.org",
    "domain2": "https://pass.johnfegan.org/x-robots",
    "sitemap_url": "https://pass.johnfegan.org/sitemap.xml",
    "verbose": true
  }'

curl -X POST http://localhost:5000/compare \
  -H "Content-Type: application/json" \
  -d '{
    "domain1": "https://pass.johnfegan.org",
    "domain2": "https://pass.johnfegan.org/x-robots",
    "sitemap_url": "https://pass.johnfegan.org/sitemap.xml",
    "skip_checks": ["x_robots_tag"],
    "verbose": true
  }'
```

