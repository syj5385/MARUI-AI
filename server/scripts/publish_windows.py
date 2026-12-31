"""Sign the Windows update on the release Mac and atomically publish verified bytes."""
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


INSTALL = """
import os, hashlib, json, base64, sys, pathlib
path = pathlib.Path(sys.argv[1])
incoming = pathlib.Path(sys.argv[2])
envelope = sys.stdin.buffer.read()
data = json.loads(base64.b64decode(json.loads(envelope)['payload']))
with incoming.open('rb') as stream:
    if hashlib.file_digest(stream,'sha256').hexdigest() != data['sha256']:
        raise ValueError("Copy failed")
os.replace(incoming,path)
tmp = path.with_suffix('.json.tmp')
tmp.write_bytes(envelope)
os.replace(tmp,path.parent/'release.json')
"""
VERIFY = """
import urllib.request
url = "http://127.0.0.1:8000/v1/windows/update"
with urllib.request.urlopen(url,timeout=15) as response:
    if json.load(response) != json.loads(envelope):
        raise ValueError("Gateway update metadata mismatch")
with urllib.request.urlopen(url + "/installer",timeout=90) as response:
    if hashlib.file_digest(response,"sha256").hexdigest() != data["sha256"]:
        raise ValueError("Gateway installer download mismatch")
for old in path.parent.glob("MaruiWindowsNative-Setup-*.exe"):
    if old != path:
        old.unlink()
"""


if __name__ == "__main__":
    key = Path.home()/".config/marui-release/windows-v1.pem"
    version = os.environ["WINDOWS_VERSION"]
    path, envelope = build(Path(sys.argv[1]),version,os.getenv("NOTES",""),key)
    if "--verify-only" not in sys.argv:
        container = os.getenv("MARUI_GATEWAY_CONTAINER","llm-gateway-gateway-1")
        target = Path("/state/gateway/windows-releases")/path.name
        incoming = target.with_suffix(".incoming")
        subprocess.run(["docker","exec",container,"mkdir","-p",str(target.parent)],check=True)
        subprocess.run(["docker","cp",str(path),f"{container}:{incoming}"],check=True)
        subprocess.run(["docker","exec","-i",container,"python","-c",INSTALL+VERIFY,str(target),str(incoming)],
                       input=envelope,check=True)
