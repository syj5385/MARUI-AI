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
    assert (await server.get(endpoint)).json() == {"available": False}
    assert (await server.get(endpoint+"/installer")).status_code == 404
    key = tmp_path/"test.pem"
    subprocess.run(["openssl","genrsa","-out",str(key),"3072"], check=True)
    public = subprocess.check_output(["openssl","rsa","-in",str(key),"-pubout","-outform","DER"])
    monkeypatch.setattr(publisher,"PUBLIC_KEY",base64.b64encode(public).decode())
    exe = tmp_path/"MaruiWindowsNative-Setup-1.2.3.exe"
    exe.write_bytes(b"MZfake")
    checksum = Path(str(exe)+".sha256")
    checksum.write_text(f"{hashlib.sha256(exe.read_bytes()).hexdigest()}  {exe.name}")
    path,raw = publisher.build(tmp_path,"1.2.3","릴리스",key)
    folder = server.gateway.db.path/"windows-releases"
    folder.mkdir()
    subprocess.run(["python3","-c",publisher.INSTALL,str(folder/exe.name),str(path)],input=raw,check=True)
    info = await server.get(endpoint)
    assert info.json()==json.loads(raw) and info.headers["cache-control"]=="no-store"
    assert (await server.get(endpoint+"/installer")).content==b"MZfake"
    (folder/exe.name).write_bytes(b"truncated")
    assert (await server.get(endpoint+"/installer")).status_code==404
    exe.write_bytes(b"MZaltered")
    with pytest.raises(ValueError, match="checksum"):
        publisher.build(tmp_path,"1.2.3","",key)
    (folder/"release.json").write_bytes(b"invalid")
    assert (await server.get(endpoint)).json()=={"available":False}
