"""Trusted HTTPS relay, executed with -ISB under its own UID. No user packages or proxies."""
import base64
import http.client
import ipaddress
import json
import socket
import ssl
import sys
from urllib.parse import urlsplit


def allowed(address):
    ip=ipaddress.ip_address(address)
    if getattr(ip,"ipv4_mapped",None):
        ip=ip.ipv4_mapped
    if ip.is_multicast or ip.is_unspecified or ip.is_link_local or ip.is_loopback or ip.is_reserved:
        return False
    networks=("10.0.0.0/8","172.16.0.0/12","192.168.0.0/16","fc00::/7")
    return ip.is_global or any(ip in ipaddress.ip_network(net) for net in networks)


def connect(url):
    # Resolve only once, keep the registered name for TLS and hostname verification.
    dest=urlsplit(url)
    if (dest.scheme!="https" or not dest.hostname or dest.username is not None or dest.query
            or dest.fragment or "%" in dest.netloc or "\\" in url):
        raise ValueError
    port=dest.port or 443
    addresses=socket.getaddrinfo(dest.hostname,port,type=socket.SOCK_STREAM)
    if not addresses or not all(allowed(a[4][0]) for a in addresses):
        raise ValueError
    conn=http.client.HTTPSConnection(dest.hostname,port,timeout=10,context=ssl.create_default_context())
    conn._create_connection=lambda *a,**kw: socket.create_connection(addresses[0][4][:2],timeout=10)
    return conn,dest.path or "/"


def challenge(dest,path,method,credentials):
    # Never send the requested action to obtain a challenge. No automatic replay.
    import hashlib
    import secrets
    from urllib.request import parse_http_list,parse_keqv_list
    client,_=connect(dest)
    try:
        client.request("HEAD",path)
        response=client.getresponse()
        scheme,_,params=(response.getheader("WWW-Authenticate") or "").partition(" ")
        if response.status!=401 or scheme.lower()!="digest":
            raise ValueError
        fields=parse_keqv_list(parse_http_list(params))
    finally:
        client.close()
    if fields.get("algorithm","").lower()!="sha-256" or "auth" not in fields.get("qop","").replace(" ","").split(","):
        raise ValueError
    realm,nonce,user=fields["realm"],fields["nonce"],credentials["username"]
    cnonce=secrets.token_hex(16)
    def digest(value):
        return hashlib.sha256(value.encode()).hexdigest()
    first=digest(user+":"+realm+":"+credentials["password"])
    last=digest(method+":"+path)
    proof=digest(f"{first}:{nonce}:00000001:{cnonce}:auth:{last}")
    data=dict(username=user,realm=realm,nonce=nonce,uri=path,response=proof,cnonce=cnonce)
    if "opaque" in fields:
        data["opaque"]=fields["opaque"]
    if not all(v.isascii() and v.isprintable() for v in data.values()):
        raise ValueError
    return "Digest algorithm=SHA-256, qop=auth, nc=00000001, "+", ".join(
        k+"="+json.dumps(v) for k,v in data.items())


def media(response,kind,private):
    import time
    mime=response.getheader("Content-Type","").split(";")[0].lower()
    if mime!=kind:
        return {"error":"media_type_changed"}
    if kind!="multipart/x-mixed-replace":
        raw=response.read(524289)
        if len(raw)>524288 or not raw:
            return {"error":"output_limit"}
        if any(s and s.encode() in raw for s in private):
            return {"error":"private_response"}
        return {"status":200,"content":base64.b64encode(raw).decode()}
    deadline=time.monotonic()+15
    pending=bytearray()
    count=0
    last=0
    remaining=8*1024**2
    while time.monotonic()<deadline and remaining>0:
        block=response.read1(16384)
        if not block:
            break
        remaining-=len(block)
        pending.extend(block)
        if len(pending)>280000:
            return {"error":"output_limit"}
        while (start:=pending.find(b"\xff\xd8\xff"))>=0 and (end:=pending.find(b"\xff\xd9",start))>=0:
            frame=bytes(pending[start:end+2])
            del pending[:end+2]
            if any(s and s.encode() in frame for s in private):
                return {"error":"private_response"}
            if time.monotonic()-last>=.2:
                print(json.dumps({"frame":base64.b64encode(frame).decode()}),flush=True)
                count+=1
                last=time.monotonic()
    return {"status":200,"frames":count} if count else {"error":"media_unavailable"}


def exchange(spec):
    target=spec["target"]
    auth=spec.get("authorization")
    method=target["method"]
    if method not in ("GET","POST","PUT","PATCH","DELETE"):
        raise ValueError
    client,path=connect(target["url"])
    headers={"Accept":"application/json","Accept-Encoding":"identity","Connection":"close"}
    private=[]
    if isinstance(auth,dict):
        private.extend(auth.values())
        auth=challenge(target["url"],path,method,auth)
        private.append(auth.split('response="',1)[1].split('"')[0])
    if auth:
        headers["Authorization"]=auth
    if spec.get("media"):
        headers["Accept"]=spec["media"]
    body=None
    if spec.get("payload") is not None:
        body=json.dumps(spec["payload"],allow_nan=False).encode()
        headers["Content-Type"]="application/json"
    try:
        client.request(method,path,body=body,headers=headers)
        response=client.getresponse()
        result={"status":response.status}
        if response.status in (401,403) and auth:
            return {"error":"credential_rejected"}
        fields=json.loads(target["fields"])
        if response.status==200 and spec.get("media"):
            if auth:
                private.extend([auth,auth.split(" ",1)[1]])
                if auth.startswith("Basic "):
                    private.extend(base64.b64decode(private[-1]).decode().split(":",1))
            return media(response,spec["media"],private)
        if not 200<=response.status<300 or response.status==204 or not fields:
            return result
        raw=response.read(65537)
        if len(raw)>65536:
            return {"error":"output_limit"}
        obj=json.loads(raw)
        if not isinstance(obj,dict):
            raise ValueError
        values={k:obj[k] for k in fields if k in obj and type(obj[k]) in (str,int,float,bool,type(None))}
        if auth:
            private+=[auth,auth.split(" ",1)[1]]
            if auth.startswith("Basic "):
                private.extend(base64.b64decode(private[1]).decode().split(":",1))
            if any(s and s in str(v) for s in private for v in values.values()):
                return {"error":"private_response"}
        json.dumps(values,allow_nan=False)
        return result|{"data":values}
    finally:
        client.close()


if __name__=="__main__":
    try:
        print(json.dumps(exchange(json.load(sys.stdin)),allow_nan=False))
    except Exception:
        print('{"error":"http_result_unknown"}')
