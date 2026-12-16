"""Validate direct tool preview data locally. This module never opens a connection."""
import base64
from .sheets_mcp_client import SheetsMcpError


def jpeg(arguments):
    try:
        if set(arguments)=={"content"} and isinstance(arguments["content"],str):
            data=base64.b64decode(arguments["content"],validate=True)
            if len(data)<=192*1024 and data.startswith(b"\xff\xd8\xff") and data.endswith(b"\xff\xd9"):
                return arguments["content"]
    except ValueError:
        pass
    raise SheetsMcpError("media_unavailable")
