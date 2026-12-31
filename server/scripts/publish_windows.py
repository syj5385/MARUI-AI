"""Prepare a signed Windows manifest next to the GitHub Release installer."""
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

PUBLIC_KEY = "MIIBojANBgkqhkiG9w0BAQEFAAOCAY8AMIIBigKCAYEAmthL70GMA/o5A2HUjFSnOhXoiuCNbHyhNcVAQfi8j3pQKnifl+QrANIERgPIKetdnrCuGYKiTW79D4av0Fu7BxfZc/gQxk+LG9RqCcHoCSjoN3zfKUmsbFJsvh9bjiPMrezPcxvuhq/1vcb1S8xrdzfKvnscBTBQoDpahSFvrzkB2yJkKarLuMxEonr1xOc1ZTJfVPjCsge+09WKGK82pnqUb1IQmEDeFo/pwEKVIHi0E+/2+f7YRM55z4YbihAiR2vNzdlHWT465qy4S9qqCWXdEiVy8om8sDMNG7wAJfHAMDuwjKCW7ukcH3k7XVRcRLcDTWtc/1/MHrOv/xwSDwLpobKMgQyy9ZnRmZY+apX2s3Sk9vcILfTg523LRDNfLSJSzx7TLdUUDGxy9Fqr7JYeRjAEnpoeQiJiM+uJ5dqbu1N/NEMUAn+Y7KyVmFRYVM1pSxeJz599RkJ0ih0EQTa/bHJDqhkifGC8jS1YRRoq4beYfXfSYsPz8xDD3Vn1AgMBAAE="


def build(folder, version, notes, key):
    if not re.fullmatch(r"[0-9]{1,5}(?:\.[0-9]{1,5}){2}", version):
        raise ValueError("Invalid Windows version")
    path = folder / f"MaruiWindowsNative-Setup-{version}.exe"
    if not 0 < path.stat().st_size <= 512 * 1024**2 or path.is_symlink():
        raise ValueError("Invalid installer")
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for piece in iter(lambda: stream.read(1024*1024), b""):
            h.update(piece)
    if Path(str(path)+".sha256").read_text().split() != [h.hexdigest(),path.name]:
        raise ValueError("Installer checksum mismatch")
    public = subprocess.check_output(["openssl","rsa","-in",str(key),"-pubout","-outform","DER"])
    if public != base64.b64decode(PUBLIC_KEY):
        raise ValueError("Unexpected Windows release key")
    payload = json.dumps(dict(version=version, size=path.stat().st_size, sha256=h.hexdigest(),
                              notes=notes[:1500]), ensure_ascii=False).encode()
    signature = subprocess.check_output(["openssl","dgst","-sha256","-sign",str(key)], input=payload)
    return path, json.dumps(dict(payload=base64.b64encode(payload).decode(),
                                 signature=base64.b64encode(signature).decode())).encode()


if __name__ == "__main__":
    key = Path.home()/".config/marui-release/windows-v1.pem"
    folder = Path(sys.argv[1])
    _, envelope = build(folder, os.environ["WINDOWS_VERSION"], os.getenv("NOTES", ""), key)
    (folder / "windows-update.json").write_bytes(envelope)
