"""Operator-provided public endpoints only. Never forward Gateway credentials."""
import os
import re
from urllib.parse import urlsplit


overrides = {}


def configure(settings):
    global overrides
    overrides = {"HTTP_PROXY": settings["proxy"], "HTTPS_PROXY": settings["proxy"],
                 "PYPI": settings["pypi"], "NPM": settings["npm"]}


def environment():
    values = {}
    for suffix, name in (("HTTP_PROXY", "HTTP_PROXY"), ("HTTPS_PROXY", "HTTPS_PROXY"),
                         ("NO_PROXY", "NO_PROXY"), ("PYPI", "PIP_INDEX_URL"),
                         ("NPM", "npm_config_registry")):
        value = overrides.get(suffix) or os.getenv("KEY_RUNNER_" + suffix, "")
        if not value:
            continue
        # Also used as one sshd SetEnv argument. Reject quoting and extra directives.
        if not re.fullmatch(r"[a-zA-Z0-9./:,\[\]_*+-]+", value):
            raise ValueError("invalid public runner endpoint")
        if suffix != "NO_PROXY":
            url = urlsplit(value)
            if url.scheme not in ("http", "https") or not url.hostname:
                raise ValueError("invalid runner URL")
        values[name] = value
        if suffix.endswith("PROXY"):
            values[name.lower()] = value
    if os.getenv("KEY_RUNNER_CA") == "1":
        for name in ("PIP_CERT", "REQUESTS_CA_BUNDLE", "NODE_EXTRA_CA_CERTS", "SSL_CERT_FILE"):
            values[name] = "/etc/ssl/certs/ca-certificates.crt"
    return values


def arguments(flag):
    return [part for key, value in environment().items() for part in (flag, f"{key}={value}")]


def ssh_options():
    entries = [f"{key}={value}" for key, value in environment().items()]
    return ["-o", "SetEnv=" + " ".join(entries)] if entries else []
