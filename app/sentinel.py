import os, csv, json, sqlite3, requests, time, tempfile, traceback
from urllib.parse import urlparse
from lxml import html
from quart import Quart, request, jsonify, send_from_directory

## Import functions in app/*.py files
from app.db_management import create_db_table, save_to_db, save_evaluation_to_db, load_crawled_data
from app.db_management import load_page_from_temp_db, save_page_to_temp_db, create_temp_compare_db, cleanup_temp_db
from app.file_handlers import extract_urls, extract_headers, get_normalized_headers, extract_xpaths, extract_schema_types
from app.evaluation import evaluate_page, save_csv_report
from app.seoToolz import (
    get_urls,
    crawl_sitemaps_list,
    is_crawlable,
    evaluate_html,
    run_xpath_checks,
    fetch_page,
    crawl_urls_async,
    crawl_from_csv,
    crawl_from_list,
    crawl_from_sitemap,
    normalize_domain
)

## Import CSV naming conventions & script standards
import app.constants
from app.constants import CsvFields, REPORT_DIR

app = Quart(__name__)

@app.route('/download-csv/<path:filename>', methods=['GET'])
async def download_csv(filename):
    try:
        return await send_from_directory('reports', filename, as_attachment=True)
    except FileNotFoundError:
        return jsonify({"error": "CSV file not found"}), 404

@app.route('/crawl', methods=['POST'])
async def crawl():
    try:
        data = await request.get_json() if request.is_json else await request.form
        store = str(data.get("store", "true")).lower() == "true"
        skip_checks = data.get("skip_checks", [])
        verbose = str(data.get("verbose", "false")).lower() == "true"
        js_render = str(data.get("js_render", "false")).lower() == "true"
        clean = str(data.get('clean', 'true')).lower() == 'true'

        evaluations = []

        # Normalize domain
        domain = normalize_domain(data.get("domain"))
        if not domain:
            return jsonify({"error": "Missing or invalid 'domain' field"}), 400

        # Extract headers and ensure User-Agent is set
        headers = await get_normalized_headers(request)

        # Extract URLs and XPaths
        urls = await extract_urls(request)
        xpath_expectations = await extract_xpaths(request)

        # Required schema
        required_schema_types = await extract_schema_types(request)

        # Create DB + crawl table
        db_file, table_name = create_db_table(domain, clean=clean)

        # Crawl and optionally store
        if not js_render:
            results = await crawl_urls_async(urls, headers)
            for result in results:
                original_url = result.get("url") or result.get("final_url")
                final_url = result.get("final_url")
                status = result.get("status_code")
                html = result.get("html")

                # Handle missing or failed content more explicitly
                if not original_url or not final_url or not html or status is None:
                    print(f"[ERROR] Incomplete crawl for URL: {original_url or 'UNKNOWN'}")
                    print(json.dumps(result, indent=2))

                    # Still save a record if store=True to track the failure
                    if store:
                        save_to_db(
                            domain,
                            original_url or "UNKNOWN",
                            final_url or original_url or "UNKNOWN",
                            html or "",
                            status or -1,
                            result.get("headers", {}),
                            result.get("redirects", [])
                        )

                        # Add an artificial evaluation so it's visible in the report
                        evaluations.append({
                            "original_url": original_url or "UNKNOWN",
                            "final_url": final_url or "UNKNOWN",
                            "status_code": status or -1,
                            "pass": False,
                            "errors": [{"type": "crawl", "message": "Missing HTML or status"}],
                            "is_indexable": False,
                            "crawlable": False,
                            "xpath_checks": []
                        })

                    continue  # skip normal evaluation for failed crawls

                print(f"[{status}] {original_url} → {final_url}")

                if store:
                    save_to_db(
                        domain,
                        original_url,
                        final_url,
                        html,
                        status,
                        result.get("headers", {}),
                        result.get("redirects", [])
                    )



        else:
            for url in urls:
                result = fetch_page(url, headers=headers, js_render=True)
                print(f"[{result['status_code']}] {url} → {result['final_url']}")
                if store:
                    save_to_db(
                        domain,
                        url,
                        result["final_url"],
                        result["html"],
                        result["status_code"],
                        result.get("headers", {}),
                        result.get("redirects", [])
                    )

        print("Loading crawled data...")
        crawled_data = load_crawled_data(domain)

        print("Evaluating pages...")
        for page in crawled_data:
            evaluation = evaluate_page(page, xpath_expectations, skip_checks=skip_checks, required_schema_types=required_schema_types)
            evaluations.append(evaluation)
            if store:
                save_evaluation_to_db(domain, evaluation)

        overall_pass = all(e.get("pass", False) for e in evaluations)

        # Create CSV if failures occurred
        csv_report_path = None
        csv_filename = None

        if not overall_pass:
            csv_report_path = save_csv_report(domain, evaluations, xpath_expectations)
            csv_filename = os.path.basename(csv_report_path)

        # Return full response only if verbose
        if verbose:
            failed_urls = [
                {
                    "url": e["original_url"],
                    "final_url": e["final_url"],
                    "errors": e.get("errors", []),
                    "status_code": e["status_code"]
                }
                for e in evaluations if not e.get("pass", True)
            ]
            return jsonify({
                "pass": overall_pass,
                "domain": domain,
                "js_render": js_render,
                "evaluations": evaluations,
                "clean": clean,
                "skip_checks": skip_checks,
                "url_count": len(urls),
                "csv_report": f"/download-csv/{csv_filename}" if csv_filename else None,
                "failed_urls": failed_urls
            }), 200

        # Success, minimal response
        response = {
            "pass": overall_pass,
            "domain": domain,
            "js_render": js_render,
            "clean": clean,
            "skip_checks": skip_checks,
            "url_count": len(urls)
        }
        if csv_report_path:
            response["csv_report"] = f"/download-csv/{csv_filename}"
        return jsonify(response), 200

    except ValueError as ve:
        return jsonify({"error": str(ve)}), 400
    except Exception as e:
        traceback_str = traceback.format_exc()
        print("[ERROR] Exception occurred:\n", traceback_str)  # log full traceback
        return jsonify({
            "error": "Server error",
            "details": str(e),
            "traceback": traceback_str
        }), 500



def format_errors(errors, triggered_fields):
    out = []
    for e in errors:
        if e["type"] == "non_indexable":
            details = e.get("details", {})
            for field in triggered_fields:
                got = details.get(field)
                if field == "status" and got != 200:
                    out.append(f"{field}: expected 200, got {got}")
                elif field == "meta_robots" and "noindex" in got.lower():
                    out.append(f"{field}: expected no 'noindex', got {got}")
                elif field == "canonical_href":
                    final_url = details.get("final_url")
                    if got and final_url and got != final_url:
                        out.append(f"{field}: expected {final_url}, got {got}")
        elif e["type"] == "xpath_mismatch" and "xpath checks changed" in triggered_fields:
            xpath = e.get("xpath")
            expected = e.get("expected")
            actual = e.get("actual")
            if expected != actual:
                out.append(f"{xpath}: expected {expected}, got {actual}")
    return ", ".join(out)

# Route for the /crawl-compare endpoint used for crawl versus crawl (staging vs. live etc.)
@app.route('/compare', methods=['POST'])
async def compare():
    try:
        data = await request.get_json() if request.is_json else await request.form
        domain1 = data.get("domain1")
        domain2 = data.get("domain2")
        mode = data.get("mode", "parity").lower()
        skip_checks = data.get("skip_checks", [])
        concurrency = int(data.get("concurrency", 5))
        verbose = str(data.get("verbose", "false")).lower() == "true"

        if not domain1 or not domain2:
            return jsonify({"error": "Missing 'domain1' or 'domain2' field"}), 400

        urls = await extract_urls(request)
        if not urls:
            return jsonify({"error": "No URLs provided."}), 400

        url_pairs = [(u, u.replace(domain1, domain2, 1)) for u in urls]

        temp_db = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        temp_db_path = temp_db.name
        temp_db.close()
        create_temp_compare_db(temp_db_path)

        flat_urls = [u for pair in url_pairs for u in pair]


        headers = await get_normalized_headers(request)

        fetched_pages = await crawl_urls_async(flat_urls, headers, chunk_size=concurrency)
        for page in fetched_pages:
            save_page_to_temp_db(temp_db_path, page)

        results = []
        failed = False
        for url1, url2 in url_pairs:
            page1 = load_page_from_temp_db(temp_db_path, url1)
            page2 = load_page_from_temp_db(temp_db_path, url2)

            if not page1 or not page2:
                results.append({
                    "path": urlparse(url1).path,
                    "url1": url1,
                    "url2": url2,
                    "match": False,
                    "error": "One or both pages missing"
                })
                failed = True
                continue

            eval1 = evaluate_page(page1, {}, skip_checks=skip_checks, mode=mode)
            eval2 = evaluate_page(page2, {}, skip_checks=skip_checks, mode=mode)

            diffs = []
            if eval1.get("pass") != eval2.get("pass"):
                diffs.append("Mismatch")
            if eval1.get("is_indexable") != eval2.get("is_indexable"):
                diffs.append("Indexability differs")
            if eval1.get("crawlable") != eval2.get("crawlable"):
                diffs.append("Crawlability differs")
            if eval1.get("xpath_checks") != eval2.get("xpath_checks"):
                diffs.append("XPath check results differ")

            match = len(diffs) == 0
            if not match:
                failed = True

            results.append({
                "path": urlparse(url1).path,
                "url1": url1,
                "url2": url2,
                "match": match,
                "url1_pass": eval1.get("pass"),
                "url2_pass": eval2.get("pass"),
                "differences": diffs,
                "url1_errors": eval1.get("errors", []),
                "url2_errors": eval2.get("errors", [])
            })

        # Save CSV only for mismatches
        csv_filename = None
        if any(r.get("match") is False for r in results):
            timestamp = time.strftime('%Y%m%d_%H%M%S')
            safe_domain1 = normalize_domain(domain1)
            safe_domain2 = normalize_domain(domain2)
            csv_filename = f"comparison_{safe_domain1}_vs_{safe_domain2}_{timestamp}.csv"
            csv_path = os.path.join(REPORT_DIR, csv_filename)

            with open(csv_path, 'w', newline='', encoding='utf-8') as f:
                writer = csv.DictWriter(f, fieldnames=CsvFields.COMPARE)
                writer.writeheader()
                for row in results:
                    if not row.get("match", True):
                        triggered_fields = []

                        # Map differences to data keys
                        for diff in row.get("differences", []):
                            if "indexability" in diff:
                                triggered_fields += ["status", "meta_robots", "canonical_href"]
                            elif "crawlability" in diff:
                                triggered_fields.append("crawlable")
                            elif "xpath" in diff:
                                triggered_fields.append("xpath checks changed")

                        # writer.writerow({
                        #     "path": row.get("path"),
                        #     "url1": row.get("url1"),
                        #     "url2": row.get("url2"),
                        #     "match": row.get("match"),
                        #     "differences": "; ".join(row.get("differences", [])),
                        #     "url1_errors": format_errors(row.get("url1_errors", []), triggered_fields),
                        #     "url2_errors": format_errors(row.get("url2_errors", []), triggered_fields)
                        # })


                        # Identify relevant fields based on diff types
                        triggered_fields = []
                        for diff in row.get("differences", []):
                            if "indexability" in diff.lower():
                                triggered_fields += ["status", "meta_robots", "canonical_href"]
                            elif "crawlability" in diff.lower():
                                triggered_fields.append("crawlable")
                            elif "xpath" in diff.lower():
                                triggered_fields.append("xpath checks changed")

                        # Format errors cleanly
                        all_errors = []
                        if row.get("url1_errors"):
                            fe1 = format_errors(row["url1_errors"], triggered_fields)
                            if fe1:
                                all_errors.append(fe1)
                        if row.get("url2_errors"):
                            fe2 = format_errors(row["url2_errors"], triggered_fields)
                            if fe2:
                                all_errors.append(fe2)

                        writer.writerow({
                            "path": row.get("path"),
                            "url1": row.get("url1"),
                            "url2": row.get("url2"),
                            "match": row.get("match"),
                            "differences": ", ".join(row.get("differences", [])),
                            "errors": "; ".join(all_errors) or "no detailed errors"
                        })


        cleanup_temp_db(temp_db_path)

        # Return minimal result unless verbose
        if not verbose:
            response = {
                "domain1": domain1,
                "domain2": domain2,
                "pass": not failed,
                "total_urls": len(url_pairs),
                "csv_report": f"/download-csv/{csv_filename}" if csv_filename else None
            }
            return jsonify(response), 200

        # Full verbose response
        return jsonify({
            "domain1": domain1,
            "domain2": domain2,
            "pass": not failed,
            "result_count": len(results),
            "results": results,
            "csv_report": f"/download-csv/{csv_filename}" if csv_filename else None
        }), 200

    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({"error": "Server error", "details": str(e)}), 500

## crawl over crawl change detection reporting
@app.route('/crawl-compare', methods=['POST'])
async def crawl_compare():
    try:
        data = await request.get_json() if request.is_json else await request.form

        domain = data.get('domain')
        if not domain:
            return jsonify({"error": "Missing 'domain' field"}), 400

        clean = str(data.get("clean", "false")).lower() == "true"
        store = str(data.get("store", "true")).lower() == "true"
        verbose = str(data.get("verbose", "false")).lower() == "true"
        skip_checks = data.get("skip_checks", [])

        try:
            new_urls = set(await extract_urls(request))
        except ValueError as ve:
            return jsonify({"error": str(ve)}), 400

        # Load old data
        try:
            old_data = load_crawled_data(domain)
        except FileNotFoundError:
            return jsonify({"error": f"No previous crawl found for {domain}"}), 400

        old_urls = set(page["original_url"] for page in old_data)
        old_map = {page["original_url"]: page for page in old_data}

        added_urls = sorted(new_urls - old_urls)
        removed_urls = sorted(old_urls - new_urls)
        common_urls = sorted(new_urls & old_urls)

        headers = await get_normalized_headers(request)

        # Create new crawl table if needed
        if clean:
            create_db_table(domain, clean=True)

        crawled_pages = await crawl_urls_async(list(new_urls), headers)
        new_map = {}
        evaluations = []

        for page in crawled_pages:
            original_url = page.get("url", page.get("final_url"))
            page["original_url"] = original_url
            page["status"] = page.get("status_code")
            result = evaluate_page(page, {}, skip_checks=skip_checks)
            evaluations.append(result)
            new_map[original_url] = result
            if store:
                save_to_db(domain, original_url, page["final_url"], page["html"], page["status_code"], page.get("headers", {}), page.get("redirects", []))
                save_evaluation_to_db(domain, result)

        # Compare common URLs
        changed = []
        for url in common_urls:
            before = evaluate_page(old_map[url], {}, skip_checks=skip_checks)
            after = new_map.get(url)
            if not after:
                continue
            differences = []
            if before.get("pass") != after.get("pass"):
                differences.append("pass changed")
            if before.get("is_indexable") != after.get("is_indexable"):
                differences.append("indexability changed")
            if before.get("crawlable") != after.get("crawlable"):
                differences.append("crawlability changed")
            if before.get("xpath_checks") != after.get("xpath_checks"):
                differences.append("xpath checks changed")

            if differences:
                changed.append({
                    "url": url,
                    "before": before,
                    "after": after,
                    "differences": differences
                })

        # Save report
        timestamp = time.strftime('%Y%m%d_%H%M%S')
        safe_domain = normalize_domain(domain)
        filename = f"crawl_compare_{safe_domain}_{timestamp}.csv"
        filepath = os.path.join(REPORT_DIR, filename)

        with open(filepath, 'w', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=CsvFields.CRAWL_COMPARE)
            writer.writeheader()
            for row in changed:
                writer.writerow({
                    "url": row["url"],
                    "differences": "; ".join(row["differences"]),
                    "pass_before": row["before"].get("pass"),
                    "pass_after": row["after"].get("pass")
                })

        response = {
            "status": "Crawl compare complete",
            "domain": domain,
            "url_count_old": len(old_urls),
            "url_count_new": len(new_urls),
            "added_count": len(added_urls),
            "removed_count": len(removed_urls),
            "changed_count": len(changed),
            "csv_report": f"/download-csv/{filename}"
        }

        if verbose:
            response["added_urls"] = added_urls
            response["removed_urls"] = removed_urls
            response["changed_urls"] = changed

        return jsonify(response), 200

    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({"error": "Server error", "details": str(e)}), 500
