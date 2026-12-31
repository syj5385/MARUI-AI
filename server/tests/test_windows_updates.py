import base64
import hashlib
import json
from pathlib import Path
import subprocess
import pytest
from test_gateway import server
from scripts import publish_windows as publisher


@pytest.mark.asyncio
async def test_windows_publish(server, tmp_path, monkeypatch):
    endpoint = "/v1/windows/update"
    assert (await server.get(endpoint)).status_code == 404
    assert (await server.get(endpoint+"/installer")).status_code == 404
    client = Path(__file__).resolve().parents[1]/"MaruiWindowsNative/src/MaruiWindowsNative.Core/Services/WindowsUpdate.cs"
    assert publisher.PUBLIC_KEY in client.read_text(encoding="utf-8")
    key = tmp_path/"test.pem"
    subprocess.run(["openssl","genrsa","-out",str(key),"3072"], check=True)
    public = subprocess.check_output(["openssl","rsa","-in",str(key),"-pubout","-outform","DER"])
    monkeypatch.setattr(publisher,"PUBLIC_KEY",base64.b64encode(public).decode())
    exe = tmp_path/"MaruiWindowsNative-Setup-1.2.3.exe"
    exe.write_bytes(b"MZfake")
    checksum = Path(str(exe)+".sha256")
    checksum.write_text(f"{hashlib.sha256(exe.read_bytes()).hexdigest()}  {exe.name}")
    path,raw = publisher.build(tmp_path,"1.2.3","릴리스",key)
    envelope = json.loads(raw)
    payload = base64.b64decode(envelope["payload"])
    data = json.loads(payload)
    assert data["version"] == "1.2.3" and data["notes"] == "릴리스"
    assert data["size"] == path.stat().st_size
    assert data["sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import padding
    serialization.load_der_public_key(public).verify(base64.b64decode(envelope["signature"]),
        payload, padding.PKCS1v15(), hashes.SHA256())
    exe.write_bytes(b"MZaltered")
    with pytest.raises(ValueError, match="checksum"):
        publisher.build(tmp_path,"1.2.3","",key)
