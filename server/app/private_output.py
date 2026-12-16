"""Reject accidental echoes before operation, artifact, history or model delivery."""
import base64
from urllib.parse import quote

def guard(values):
    if not values:
        return lambda _: None
    blocked=set()
    for v in values.values():
        raw=v.encode()
        blocked.update((raw,base64.b64encode(raw),base64.urlsafe_b64encode(raw),quote(v,safe="").encode()))
    def check(x):
        if isinstance(x,dict):
            for key,val in x.items():
                check(key)
                check(val)
        elif isinstance(x,list):
            for val in x:check(val)
        elif isinstance(x,str):
            raw=x.encode()
            blobs=[raw]
            if len(raw)>=4 and len(raw)%4==0:
                try:blobs.append(base64.b64decode(raw,validate=True))
                except ValueError:pass
            if any(part and (part==blob or len(part)>=3 and part in blob) for part in blocked for blob in blobs):
                raise ValueError("private_output")
    return check
