import os, csv, time

from app.seoToolz import (
    get_urls, is_crawlable, evaluate_html, run_xpath_checks,
    fetch_page, crawl_urls_async,
    crawl_from_csv, crawl_from_list, crawl_from_sitemap, extract_structured_data
)

from app.constants import CsvFields, REPORT_DIR

def evaluate_page(page, xpath_expectations, skip_checks=[], mode="parity", presence_check_xpaths=None, required_schema_types=None):
    if skip_checks is None:
        skip_checks = []

    errors = []
    indexability_reasons = []

    html_content = page["html"]
    original_url = page["original_url"]
    final_url = page["final_url"]
    status_code = page["status"]

    crawl_ok = True if "robots_txt" in skip_checks else is_crawlable(original_url)
    if not crawl_ok:
        errors.append({
            "type": "crawl_blocked",
            "message": "Blocked by robots.txt",
            "details": {
                "final_url": final_url
            }
        })

    html_eval = evaluate_html(html_content)

    # === Indexability ===
    meta_robots = html_eval.get("meta_robots", "").lower()

    x_robots = page.get("headers", {}).get("X-Robots-Tag", "").lower()
    if "x_robots" not in skip_checks and "noindex" in x_robots:
        indexability_reasons.append("x-robots contains 'noindex'")

    canonical_href = html_eval.get("canonical_href", "").strip()

    if "status" not in skip_checks and status_code != 200:
        indexability_reasons.append(f"status {status_code}")
    if "meta_robots" not in skip_checks and "noindex" in meta_robots:
        indexability_reasons.append("meta robots contains 'noindex'")
    if "canonical" not in skip_checks and canonical_href:
        if mode == "strict":
            if final_url != canonical_href:
                indexability_reasons.append(f"canonical mismatch: href='{canonical_href}'")


    is_indexable = len(indexability_reasons) == 0

    if not is_indexable:
        errors.append({
            "type": "non_indexable",
            "message": f"Page is not indexable ({'; '.join(indexability_reasons)})",
            "details": {
                "status": status_code,
                "meta_robots": meta_robots,
                "canonical_href": canonical_href,
                "x_robots": x_robots,
                "final_url": final_url
            }
        })

    # Extract structured data
    structured_data = extract_structured_data(html_content, final_url)
    has_valid_schema = any(d.get("valid") for d in structured_data)

    # Append schema errors if invalid
    if not has_valid_schema:
        errors.append({
            "type": "schema_org",
            "message": "Missing or invalid structured data",
            "details": structured_data
        })

    schema_types_found = set()
    for sd in structured_data:
        if isinstance(sd.get("type"), list):
            schema_types_found.update(sd["type"])
        elif sd.get("type"):
            schema_types_found.add(sd["type"])

    schema_type_results = {}
    if required_schema_types:
        for required_type in required_schema_types:
            found = required_type in schema_types_found
            schema_type_results[required_type] = found
            if not found:
                errors.append({
                    "type": "schema_missing_type",
                    "missing_type": required_type,
                    "message": f"Required schema type '{required_type}' not found in structured data"
                })

    # === XPath checks ===
    if xpath_expectations:
        xpath_results = run_xpath_checks(html_content, list(xpath_expectations.keys()))
        xpath_pass_fail = {}
        for xpath, expected in xpath_expectations.items():
            actual = len(xpath_results.get(xpath, []))
            xpath_pass_fail[xpath] = (actual == expected)
            if actual != expected:
                errors.append({
                    "type": "xpath_mismatch",
                    "xpath": xpath,
                    "actual": actual,
                    "expected": expected,
                    "message": f"{xpath} → {actual} match(es), expected {expected}"
                })
    else:
        xpath_results = {}
        xpath_pass_fail = {}

    # Final pass condition
    passed = (
        all(xpath_pass_fail.values()) if xpath_pass_fail else True
    ) and is_indexable and crawl_ok

    return {
        "original_url": original_url,
        "final_url": final_url,
        "status_code": status_code,
        "crawlable": crawl_ok,
        "html_checks": html_eval,
        "structured_data": structured_data,
        "has_valid_schema": has_valid_schema,
        "xpath_checks": xpath_results,
        "is_indexable": is_indexable,
        "structured_data": structured_data,
        "has_valid_schema": has_valid_schema,
        "schema_type_results": schema_type_results,
        "pass": passed,
        "errors": errors
    }

def save_csv_report(domain, evaluations, xpath_expectations, required_schema_types=None):
    timestamp = time.strftime('%Y%m%d_%H%M%S')
    safe_domain = domain.replace('.', '_')
    filename = f"{safe_domain}_evaluation_{timestamp}.csv"
    filepath = os.path.join(REPORT_DIR, filename)

    # Build fieldnames dynamically
    fieldnames = (
        CsvFields.BASE_EVALUATION +
        ["has_valid_schema"] +
        list(xpath_expectations.keys()) +
        (required_schema_types if required_schema_types else []) +
        CsvFields.FINAL_ERROR
    )

    with open(filepath, 'w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()

        for e in evaluations:
            if e.get("pass", True):  # Skip passing rows
                continue

            row = {
                "pass": e["pass"],
                "original_url": e["original_url"],
                "final_url": e["final_url"],
                "status_code": e["status_code"],
                "crawlable": e["crawlable"],
                "is_indexable": e.get("is_indexable", False),
                "has_valid_schema": e.get("has_valid_schema", False),
                "errors": "; ".join(
                    err.get("message", "") for err in e.get("errors", [])
                ) if e.get("errors") else ""
            }

            for xpath in xpath_expectations:
                actual_count = len(e["xpath_checks"].get(xpath, []))
                expected_count = xpath_expectations[xpath]
                row[xpath] = f"{actual_count} (expected {expected_count})"

            if required_schema_types:
                schema_results = e.get("schema_type_results", {})
                for schema_type in required_schema_types:
                    row[schema_type] = "✓" if schema_results.get(schema_type) else "✗"

            writer.writerow(row)

    return filepath