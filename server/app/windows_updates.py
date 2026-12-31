"""Signed Windows release envelopes. The client verifies the embedded public key."""
import base64
import json
import re


def release(root):
    folder = root / "windows-releases"
    try:
        envelope = json.loads((folder / "release.json").read_bytes())
        manifest = json.loads(base64.b64decode(envelope["payload"], validate=True))
        signature = base64.b64decode(envelope["signature"], validate=True)
        version = manifest["version"]
        if (not re.fullmatch(r"[0-9]{1,5}(?:\.[0-9]{1,5}){2}", version)
                or len(signature) != 384
                or not re.fullmatch("[a-f0-9]{64}", manifest["sha256"])):
            return None
        path = folder / f"MaruiWindowsNative-Setup-{version}.exe"
        if path.is_symlink() or not path.is_file() or path.stat().st_size != manifest["size"]:
            return None
        return envelope, path
    except (KeyError, ValueError, TypeError, OSError):
        return None
