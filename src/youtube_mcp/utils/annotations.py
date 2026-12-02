"""MCP tool annotations shared by all tool modules.

Clients use these hints to decide which calls need a confirmation from the
human. Every tool must carry exactly one of them (enforced in tests).
"""

from mcp.types import ToolAnnotations

# Reads only: lists, gets, searches, analytics, reporting reads, transcripts.
READ_ONLY = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=True)

# Changes or removes existing state on the channel, or publishes in its name.
DESTRUCTIVE = ToolAnnotations(readOnlyHint=False, destructiveHint=True, openWorldHint=True)

# Writes that only add something new and touch nothing that exists.
ADDITIVE = ToolAnnotations(readOnlyHint=False, destructiveHint=False, openWorldHint=True)
