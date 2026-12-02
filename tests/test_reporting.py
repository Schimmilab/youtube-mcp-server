"""Tests for bulk reporting tools with mocked YouTube API."""

import http.server
import threading
import urllib.error
import urllib.request
from unittest.mock import MagicMock, PropertyMock, patch

import pytest


class TestListTypes:
    @patch("youtube_mcp.tools.reporting.auth")
    def test_list_types(self, mock_auth):
        from youtube_mcp.tools.reporting import youtube_reporting_list_types

        mock_reporting = MagicMock()
        mock_auth.build_youtube_reporting_service.return_value = mock_reporting
        mock_reporting.reportTypes().list().execute.return_value = {
            "reportTypes": [
                {"id": "channel_basic_a3", "name": "User activity"},
                {"id": "channel_demographics_a1", "name": "Demographics"},
            ]
        }

        result = youtube_reporting_list_types()
        assert result["total"] == 2
        assert result["report_types"][0]["id"] == "channel_basic_a3"


class TestCreateJob:
    @patch("youtube_mcp.tools.reporting.auth")
    def test_create(self, mock_auth):
        from youtube_mcp.tools.reporting import youtube_reporting_create_job

        mock_reporting = MagicMock()
        mock_auth.build_youtube_reporting_service.return_value = mock_reporting
        mock_reporting.jobs().create().execute.return_value = {
            "id": "job123",
            "reportTypeId": "channel_basic_a3",
            "name": "My Job",
            "createTime": "2026-01-01T00:00:00Z",
        }

        result = youtube_reporting_create_job("channel_basic_a3", name="My Job")
        assert result["job_id"] == "job123"
        assert result["report_type_id"] == "channel_basic_a3"


class TestListJobs:
    @patch("youtube_mcp.tools.reporting.auth")
    def test_list(self, mock_auth):
        from youtube_mcp.tools.reporting import youtube_reporting_list_jobs

        mock_reporting = MagicMock()
        mock_auth.build_youtube_reporting_service.return_value = mock_reporting
        mock_reporting.jobs().list().execute.return_value = {
            "jobs": [{
                "id": "job123",
                "reportTypeId": "channel_basic_a3",
                "name": "My Job",
                "createTime": "2026-01-01T00:00:00Z",
            }]
        }

        result = youtube_reporting_list_jobs()
        assert result["total"] == 1
        assert result["jobs"][0]["job_id"] == "job123"

    @patch("youtube_mcp.tools.reporting.auth")
    def test_list_empty(self, mock_auth):
        from youtube_mcp.tools.reporting import youtube_reporting_list_jobs

        mock_reporting = MagicMock()
        mock_auth.build_youtube_reporting_service.return_value = mock_reporting
        mock_reporting.jobs().list().execute.return_value = {"jobs": []}

        result = youtube_reporting_list_jobs()
        assert result["total"] == 0


class TestListReports:
    @patch("youtube_mcp.tools.reporting.auth")
    def test_list_reports(self, mock_auth):
        from youtube_mcp.tools.reporting import youtube_reporting_list_reports

        mock_reporting = MagicMock()
        mock_auth.build_youtube_reporting_service.return_value = mock_reporting
        mock_reporting.jobs().reports().list().execute.return_value = {
            "reports": [{
                "id": "report1",
                "startTime": "2026-01-01T00:00:00Z",
                "endTime": "2026-01-02T00:00:00Z",
                "createTime": "2026-01-03T00:00:00Z",
                "downloadUrl": "https://youtubereporting.googleapis.com/report.csv",
            }]
        }

        result = youtube_reporting_list_reports("job123")
        assert result["total"] == 1
        assert result["reports"][0]["report_id"] == "report1"


GOOD_URL = "https://youtubereporting.googleapis.com/v1/media/CHANNEL/jobs/j/reports/r?alt=media"


def _mock_opener(mock_build_opener, body: bytes):
    resp = MagicMock()
    resp.read.return_value = body
    mock_build_opener.return_value.open.return_value = resp
    return mock_build_opener.return_value


class TestDownload:
    @patch("youtube_mcp.tools.reporting.auth")
    @patch("youtube_mcp.tools.reporting._build_download_opener")
    def test_download(self, mock_build_opener, mock_auth):
        from youtube_mcp.tools.reporting import youtube_reporting_download

        mock_auth.credentials.token = "test-token"
        csv_content = "date,views,watch_time\n2026-01-01,100,500\n2026-01-02,200,600\n"
        opener = _mock_opener(mock_build_opener, csv_content.encode("utf-8"))

        result = youtube_reporting_download(GOOD_URL)
        assert result["row_count"] == 2
        assert result["truncated"] is False
        assert "date,views,watch_time" in result["content"]

        req = opener.open.call_args.args[0]
        assert req.full_url == GOOD_URL
        # Token travels only as an unredirected header.
        assert req.unredirected_hdrs["Authorization"] == "Bearer test-token"
        assert "Authorization" not in req.headers

    @patch("youtube_mcp.tools.reporting.auth")
    @patch("youtube_mcp.tools.reporting._build_download_opener")
    def test_download_error(self, mock_build_opener, mock_auth):
        from youtube_mcp.tools.reporting import youtube_reporting_download

        mock_auth.credentials.token = "test-token"
        mock_build_opener.return_value.open.side_effect = Exception("timeout")

        result = youtube_reporting_download(GOOD_URL)
        assert "error" in result

    @pytest.mark.parametrize(
        "url",
        [
            "https://evil.example/r",
            "http://youtubereporting.googleapis.com/r",
            "https://youtubereporting.googleapis.com.evil.example/r",
            "https://user@evil.example/",
            "https://user@youtubereporting.googleapis.com/r",
            "https://youtubereporting.googleapis.com:8443/r",
            "file:///etc/hosts",
            "ftp://youtubereporting.googleapis.com/r",
        ],
    )
    def test_rejects_foreign_urls_without_touching_token(self, url):
        from youtube_mcp.tools import reporting

        with (
            patch.object(reporting, "auth") as mock_auth,
            patch.object(reporting, "_build_download_opener") as mock_build_opener,
            patch("urllib.request.urlopen") as mock_urlopen,
        ):
            creds = PropertyMock()
            type(mock_auth).credentials = creds
            result = reporting.youtube_reporting_download(url)

        assert "error" in result
        creds.assert_not_called()
        mock_build_opener.assert_not_called()
        mock_urlopen.assert_not_called()

    def test_opener_has_no_file_or_ftp_handler(self):
        from youtube_mcp.tools.reporting import _build_download_opener

        opener = _build_download_opener()
        kinds = {type(h) for h in opener.handlers}
        assert urllib.request.FileHandler not in kinds
        assert urllib.request.FTPHandler not in kinds
        assert urllib.request.HTTPHandler not in kinds
        assert urllib.request.HTTPSHandler in kinds
        for url in ("file:///etc/hosts", "ftp://youtubereporting.googleapis.com/r"):
            with pytest.raises(urllib.error.URLError):
                opener.open(url)


class TestRedirect:
    """A redirect must not be followed, so the token never reaches the target."""

    def test_redirect_is_not_followed(self, monkeypatch):
        from youtube_mcp.tools import reporting

        seen = []

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):  # noqa: N802
                seen.append((self.path, self.headers.get("Authorization")))
                if self.path.startswith("/start"):
                    self.send_response(302)
                    self.send_header("Location", f"http://127.0.0.1:{port}/stolen")
                    self.end_headers()
                else:
                    self.send_response(200)
                    self.end_headers()
                    self.wfile.write(b"a,b\n1,2\n")

            def log_message(self, *args):
                pass

        server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            # The production opener is HTTPS-only; give it a plain-HTTP handler for
            # the local test server, keep everything else (the redirect refusal) as is.
            real_build = reporting._build_download_opener

            def build_with_http():
                opener = real_build()
                opener.add_handler(urllib.request.HTTPHandler())
                return opener

            monkeypatch.setattr(reporting, "_build_download_opener", build_with_http)
            monkeypatch.setattr(reporting, "_validate_download_url", lambda url: None)
            mock_auth = MagicMock()
            mock_auth.credentials.token = "secret-token"
            monkeypatch.setattr(reporting, "auth", mock_auth)

            result = reporting.youtube_reporting_download(f"http://127.0.0.1:{port}/start")
        finally:
            server.shutdown()
            server.server_close()

        assert "error" in result
        assert "redirect" in result["error"]
        assert seen == [("/start", "Bearer secret-token")]
