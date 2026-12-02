"""Every tool carries MCP annotations that match what it does."""

import pytest

from youtube_mcp.server import mcp

DESTRUCTIVE_PREFIXES = ("youtube_delete_", "youtube_update_", "youtube_set_", "youtube_upload_")
DESTRUCTIVE_NAMES = {
    "youtube_post_comment",
    "youtube_reply_to_comment",
    "youtube_remove_from_playlist",
}
READ_PREFIXES = (
    "youtube_list_",
    "youtube_get_",
    "youtube_search",
    "youtube_analytics_",
    "youtube_reporting_list_",
)
READ_NAMES = {
    "youtube_trending",
    "youtube_auth_status",
    "youtube_reporting_download",
}


@pytest.fixture(scope="module")
def tools():
    return {t.name: t for t in mcp._tool_manager.list_tools()}


def test_tool_count(tools):
    # Guards against the fixture silently seeing no tools (then every check is vacuous).
    assert len(tools) == 47


def test_every_tool_has_annotations(tools):
    missing = [n for n, t in tools.items() if t.annotations is None]
    assert missing == []


def test_destructive_tools(tools):
    destructive = [
        n for n in tools if n.startswith(DESTRUCTIVE_PREFIXES) or n in DESTRUCTIVE_NAMES
    ]
    assert "youtube_delete_video" in destructive
    for name in destructive:
        ann = tools[name].annotations
        assert ann.destructiveHint is True, name
        assert ann.readOnlyHint is False, name


def test_read_only_tools(tools):
    readers = [n for n in tools if n.startswith(READ_PREFIXES) or n in READ_NAMES]
    assert "youtube_analytics_overview" in readers
    for name in readers:
        assert tools[name].annotations.readOnlyHint is True, name


def test_no_tool_is_both_read_only_and_destructive(tools):
    for name, tool in tools.items():
        ann = tool.annotations
        assert not (ann.readOnlyHint and ann.destructiveHint), name


def test_annotations_reach_the_protocol(tools):
    import asyncio

    listed = {t.name: t for t in asyncio.run(mcp.list_tools())}
    assert listed["youtube_delete_video"].annotations.destructiveHint is True
    assert listed["youtube_get_video"].annotations.readOnlyHint is True
