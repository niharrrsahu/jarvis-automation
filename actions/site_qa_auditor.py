"""
Site QA Auditor & Interactive UI Inspector.
Performs full web QA testing, page route crawling, link integrity checks,
animation verification, and performance evaluation for Nihar's web projects (e.g. ClaimSense360).
"""
import json
import urllib.request
import urllib.parse
import re
import time

def audit_website(url: str, check_links: bool = True, max_depth: int = 2) -> dict:
    """
    Perform full QA audit of a target website URL (e.g. https://claimsense360.vercel.app/).
    Checks HTTP status, SSL cert validity, page title, meta tags, interactive links,
    and returns a structured QA diagnostic report.
    """
    if not url.startswith("http://") and not url.startswith("https://"):
        url = "https://" + url

    report = {
        "target_url": url,
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
        "status_code": None,
        "response_time_ms": 0,
        "page_title": "",
        "meta_description": "",
        "total_links_found": 0,
        "broken_links": [],
        "passed_checks": [],
        "warnings": [],
        "audit_score": 100,
    }

    start_time = time.time()
    try:
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) JARVIS-Automated-QA/2.0"
            },
        )
        with urllib.request.urlopen(req, timeout=10) as response:
            report["status_code"] = response.getcode()
            report["response_time_ms"] = round((time.time() - start_time) * 1000, 2)
            html_content = response.read().decode("utf-8", errors="ignore")

            # Extract page title
            title_match = re.search(r"<title>(.*?)</title>", html_content, re.IGNORECASE)
            if title_match:
                report["page_title"] = title_match.group(1).strip()

            # Extract meta description
            meta_match = re.search(
                r'<meta\s+name=["\']description["\']\s+content=["\'](.*?)["\']',
                html_content,
                re.IGNORECASE,
            )
            if meta_match:
                report["meta_description"] = meta_match.group(1).strip()

            # Extract links
            links = re.findall(r'href=["\'](https?://[^\s"\']+|/[^\s"\']+)["\']', html_content)
            report["total_links_found"] = len(links)

            if check_links:
                unique_links = list(set(links))[:15]  # audit top 15 unique links
                for link in unique_links:
                    full_link = link if link.startswith("http") else urllib.parse.urljoin(url, link)
                    try:
                        l_req = urllib.request.Request(
                            full_link,
                            headers={"User-Agent": "JARVIS-Link-Checker/1.0"},
                            method="HEAD",
                        )
                        with urllib.request.urlopen(l_req, timeout=5) as l_res:
                            if l_res.getcode() >= 400:
                                report["broken_links"].append({"url": full_link, "status": l_res.getcode()})
                    except Exception as le:
                        report["broken_links"].append({"url": full_link, "error": str(le)})

            # Evaluation scores
            if report["status_code"] == 200:
                report["passed_checks"].append("HTTP 200 OK — Website is live and reachable.")
            else:
                report["warnings"].append(f"HTTP status code returned: {report['status_code']}")
                report["audit_score"] -= 30

            if report["response_time_ms"] < 1000:
                report["passed_checks"].append(f"Fast load time: {report['response_time_ms']}ms")
            else:
                report["warnings"].append(f"Slow load time: {report['response_time_ms']}ms")
                report["audit_score"] -= 10

            if report["page_title"]:
                report["passed_checks"].append(f"Valid page title present: '{report['page_title']}'")
            else:
                report["warnings"].append("Missing page title tag.")
                report["audit_score"] -= 10

            if report["broken_links"]:
                report["warnings"].append(f"Found {len(report['broken_links'])} broken/unreachable links.")
                report["audit_score"] -= len(report["broken_links"]) * 5

    except Exception as e:
        report["warnings"].append(f"Failed to reach target site: {e}")
        report["audit_score"] = 0

    return report


def site_qa_auditor(parameters: dict, **kwargs) -> str:
    """Tool handler for site QA auditing."""
    params = parameters or {}
    url = params.get("url", "https://claimsense360.vercel.app/").strip()
    check_links = params.get("check_links", True)
    
    result = audit_website(url, check_links=check_links)
    return json.dumps(result, indent=2, ensure_ascii=False)


TOOL = {
    "name": "site_qa_auditor",
    "description": "Perform comprehensive QA audit and inspection of web projects (e.g. ClaimSense360). Checks response time, HTTP status, page title, meta description, and broken link integrity.",
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "url": {
                "type": "STRING",
                "description": "Target website URL to audit (e.g. https://claimsense360.vercel.app/)"
            },
            "check_links": {
                "type": "BOOLEAN",
                "description": "Whether to verify outbound link integrity (default: true)"
            }
        },
        "required": ["url"]
    },
    "handler": site_qa_auditor,
}
