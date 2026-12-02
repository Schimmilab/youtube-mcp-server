"""YouTube Reporting API tools — bulk data exports.

The Reporting API provides daily CSV reports with comprehensive channel data.
Workflow: list report types -> create a job -> wait for reports to generate -> download.
Reports are generated daily and available for 60 days.
"""

import urllib.error
import urllib.parse
import urllib.request

from youtube_mcp.server import auth, mcp
from youtube_mcp.utils.annotations import ADDITIVE, READ_ONLY


@mcp.tool(annotations=READ_ONLY)
def youtube_reporting_list_types() -> dict:
    """List available report types that can be scheduled.

    Common report types:
    - channel_basic_a3: User activity (views, watch time, subs)
    - channel_demographics_a1: Age/gender breakdown
    - channel_traffic_source_a3: Traffic sources
    - channel_device_os_a3: Device and OS breakdown
    - channel_combined_a3: Combined multi-dimension report
    """
    reporting = auth.build_youtube_reporting_service()
    response = reporting.reportTypes().list().execute()

    report_types = []
    for rt in response.get("reportTypes", []):
        report_types.append({
            "id": rt["id"],
            "name": rt.get("name", ""),
        })

    return {"report_types": report_types, "total": len(report_types)}


@mcp.tool(annotations=ADDITIVE)
def youtube_reporting_create_job(report_type_id: str, name: str | None = None) -> dict:
    """Schedule a reporting job. Reports will be generated daily.

    Once created, YouTube will start generating daily CSV reports for this
    report type. It may take 24-48 hours for the first report to appear.

    Args:
        report_type_id: Report type ID (from youtube_reporting_list_types)
        name: Optional human-readable name for the job
    """
    reporting = auth.build_youtube_reporting_service()

    body = {"reportTypeId": report_type_id}
    if name:
        body["name"] = name

    response = reporting.jobs().create(body=body).execute()

    return {
        "job_id": response["id"],
        "report_type_id": response.get("reportTypeId"),
        "name": response.get("name"),
        "create_time": response.get("createTime"),
    }


@mcp.tool(annotations=READ_ONLY)
def youtube_reporting_list_jobs() -> dict:
    """List all active reporting jobs."""
    reporting = auth.build_youtube_reporting_service()
    response = reporting.jobs().list().execute()

    jobs = []
    for job in response.get("jobs", []):
        jobs.append({
            "job_id": job["id"],
            "report_type_id": job.get("reportTypeId"),
            "name": job.get("name"),
            "create_time": job.get("createTime"),
        })

    return {"jobs": jobs, "total": len(jobs)}


@mcp.tool(annotations=READ_ONLY)
def youtube_reporting_list_reports(job_id: str) -> dict:
    """List available reports for a job.

    Reports are generated daily and available for 60 days.

    Args:
        job_id: Job ID (from youtube_reporting_create_job or youtube_reporting_list_jobs)
    """
    reporting = auth.build_youtube_reporting_service()
    response = reporting.jobs().reports().list(jobId=job_id).execute()

    reports = []
    for report in response.get("reports", []):
        reports.append({
            "report_id": report["id"],
            "start_time": report.get("startTime"),
            "end_time": report.get("endTime"),
            "create_time": report.get("createTime"),
            "download_url": report.get("downloadUrl"),
        })

    return {"job_id": job_id, "reports": reports, "total": len(reports)}


REPORTING_DOWNLOAD_HOST = "youtubereporting.googleapis.com"


class _RefuseRedirects(urllib.request.HTTPRedirectHandler):
    """Never follow a redirect: the request carries the OAuth bearer token."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise urllib.error.HTTPError(
            req.full_url, code, f"redirect to {newurl!r} refused", headers, fp
        )


def _build_download_opener() -> urllib.request.OpenerDirector:
    """HTTPS only, no redirects, no file:// or ftp:// handlers."""
    opener = urllib.request.OpenerDirector()
    for handler in (
        urllib.request.HTTPSHandler(),
        urllib.request.UnknownHandler(),  # any other scheme raises URLError
        _RefuseRedirects(),
        urllib.request.HTTPDefaultErrorHandler(),
        urllib.request.HTTPErrorProcessor(),
    ):
        opener.add_handler(handler)
    return opener


def _validate_download_url(download_url: str) -> str | None:
    """Return an error message if the URL is not a YouTube Reporting download URL."""
    try:
        parts = urllib.parse.urlsplit(download_url)
        port = parts.port
    except ValueError as e:
        return f"invalid download_url: {e}"
    if parts.scheme != "https":
        return "download_url must use https"
    if parts.username is not None or parts.password is not None or "@" in parts.netloc:
        return "download_url must not contain user info"
    if parts.hostname != REPORTING_DOWNLOAD_HOST:
        return f"download_url host must be {REPORTING_DOWNLOAD_HOST}"
    if port not in (None, 443):
        return "download_url must use the default https port"
    return None


@mcp.tool(annotations=READ_ONLY)
def youtube_reporting_download(download_url: str) -> dict:
    """Download a report CSV.

    Returns the CSV content as text. For large reports, the content
    may be truncated.

    Args:
        download_url: Download URL from youtube_reporting_list_reports
    """
    url_error = _validate_download_url(download_url)
    if url_error:
        return {"error": f"Refused to download report: {url_error}"}

    credentials = auth.credentials
    req = urllib.request.Request(download_url)
    # Unredirected: even if a redirect slipped through, the token would not follow it.
    req.add_unredirected_header("Authorization", f"Bearer {credentials.token}")
    try:
        resp = _build_download_opener().open(req, timeout=60)
        content = resp.read().decode("utf-8")

        # Parse basic info
        lines = content.strip().split("\n")
        header = lines[0] if lines else ""
        row_count = len(lines) - 1 if len(lines) > 1 else 0

        # Truncate if very large
        max_chars = 50_000
        truncated = len(content) > max_chars

        return {
            "columns": header,
            "row_count": row_count,
            "truncated": truncated,
            "content": content[:max_chars],
        }
    except Exception as e:
        return {"error": f"Failed to download report: {e}"}
