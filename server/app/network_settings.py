"""Validated, credential-free, server-wide operator overrides."""
import json
import os
import re
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

FIELDS = ("proxy", "pypi", "docker", "npm")
FILENAME = "network-settings.json"


def validate(data):
    if not isinstance(data, dict) or set(data) != set(FIELDS):
        raise ValueError("network settings")
    result = {}
    for key in FIELDS:
        raw = data[key]
        if not isinstance(raw, str) or len(raw) > 512:
            raise ValueError(key)
        value = raw.strip()
        if value:
            if not re.fullmatch(r"[a-zA-Z0-9./:\[\]_-]+", value):
                raise ValueError(key)
            if key == "docker":
                value = value.removeprefix("https://").rstrip("/") + "/"
                if not re.fullmatch(r"[a-z0-9][a-z0-9.-]*(?::[0-9]+)?/(?:[a-z0-9][a-z0-9_.-]*/)*", value):
                    raise ValueError(key)
            url = urlsplit("https://" + value if key == "docker" else value)
            if (url.scheme not in ("http", "https") or not url.hostname or url.port == 0
                    or url.netloc.endswith(":") or (key == "proxy" and url.path not in ("", "/"))
                    or any(part in (".", "..") for part in url.path.split("/"))):
                raise ValueError(key)
        result[key] = value
    return result


def read(root):
    try:
        return validate(json.loads((root / FILENAME).read_text()))
    except FileNotFoundError:
        return dict.fromkeys(FIELDS, "")


def save(root, settings):
    values = validate(settings)
    with tempfile.NamedTemporaryFile(mode="w", dir=root, delete=False) as f:
        json.dump(values, f)
    os.replace(f.name, root / FILENAME)
    return values
