"""Opt-in media smoke test. Only a loopback RTSP fixture, no real accounts or network."""
import base64
import json
import os
import subprocess
from pathlib import Path

from app import tool_controller as tc, tool_runtime
from app.private_output import guard

SCRIPT = r'''
import av, base64, re, socket, struct, threading
from PIL import Image
import io

def stream(listener, sample):
    units = re.split(b'\x00\x00(?:\x00)?\x01', sample)[1:]
    assert units and all(len(nal)<1400 for nal in units)
    with listener, listener.accept()[0] as conn:
        conn.settimeout(6)
        f=conn.makefile('rb')
        while True:
            first=f.readline()
            if not first: return
            method=first.split()[0]
            headers={}
            while (line:=f.readline().strip()):
                k,v=line.split(b':',1)
                headers[k.lower()]=v.strip()
            status='200 OK'
            extra='Session: demo1234\r\n'
            body=''
            if method==b'OPTIONS':
                extra='Public: OPTIONS, DESCRIBE, SETUP, PLAY, TEARDOWN\r\n'
            elif method==b'DESCRIBE':
                if headers.get(b'authorization') != b'Basic '+base64.b64encode(b'fixture:demo-only'):
                    status='401 Unauthorized'
                    extra='WWW-Authenticate: Basic realm="fixture"\r\n'
                else:
                    extra='Content-Type: application/sdp\r\n'
                    body=('v=0\r\no=- 1 1 IN IP4 127.0.0.1\r\ns=demo\r\nt=0 0\r\n'
                          'm=video 0 RTP/AVP 96\r\na=rtpmap:96 H264/90000\r\na=control:trackID=0\r\n')
            elif method==b'SETUP':
                extra+='Transport: RTP/AVP/TCP;unicast;interleaved=0-1\r\n'
            response=f"RTSP/1.0 {status}\r\nCSeq: {headers[b'cseq'].decode()}\r\n{extra}Content-Length: {len(body)}\r\n\r\n{body}"
            conn.sendall(response.encode())
            if method==b'PLAY':
                seq=1
                for i in range(32):
                    for j,nal in enumerate(units):
                        packet=struct.pack('!BBHII',128,224 if j==len(units)-1 else 96,seq,i*9000,1234)+nal
                        conn.sendall(b'$\0'+struct.pack('!H',len(packet))+packet)
                        seq+=1
            if method==b'TEARDOWN': return

capture_run = run

def run(job, operation):
    listener=socket.socket()
    listener.bind(('127.0.0.1',0))
    listener.listen(1)
    port=listener.getsockname()[1]
    threading.Thread(target=stream,args=(listener,base64.b64decode(job['sample'])),daemon=True).start()
    real_open=av.open
    def loopback(url,*args,**kwargs):
        assert url.endswith('@10.1.2.3:554/stream2')
        return real_open(url.replace('@10.1.2.3:554/',f'@127.0.0.1:{port}/'),*args,**kwargs)
    av.open=loopback
    result=capture_run({'arguments':{'device':'10.1.2.3','stream':'stream2'}},operation)
    assert result.get('ok'),result.get('reason')
    jpeg=base64.b64decode(result['_attachments'][0]['content'])
    assert Image.open(io.BytesIO(jpeg)).size==(160,120)
    return result
'''


def test_loopback_frame():
    sample=subprocess.check_output(['ffmpeg','-loglevel','error','-f','lavfi','-i','color=c=blue:s=160x120:r=10',
        '-frames:v','1','-c:v','libx264','-preset','ultrafast','-tune','zerolatency','-f','h264','pipe:1'])
    image=os.environ.get('MEDIA_TEST_IMAGE','llm-gateway-key-runner:bounded')
    source=(Path(__file__).resolve().parents[1]/'examples/rtsp-frame/scripts/rtsp_frame.py').read_text()
    job=dict(files=[dict(path='rtsp_frame.py',source=source),dict(path='demo.py',source=SCRIPT)],input=dict(sample=base64.b64encode(sample).decode()),
             private_input=True,bridge=True)
    private=dict(username='fixture',password='demo-only')
    args=tc.limits('marui-media-test-'+os.urandom(5).hex(),'media-check',tc.NETWORK,direct=False)
    assert args[args.index('--network')+1]=='none'
    cmd=['docker','run','--rm',*args,'--user','65534:65534','--entrypoint','/usr/bin/python3',image,
         '-ISB','-u','-c','DIRECT=True\n'+tc.NETWORK_GUARD+'\n'+tc.WORKER]
    output=subprocess.check_output(cmd,input=tc.canonical(job)+b'\n'+tc.canonical(private)+b'\n',timeout=25)
    result=json.loads(output)['result']
    guard(private)(result)
    (name,data),=tool_runtime.attachments(result)
    assert name=='camera.jpg' and data.startswith(b'\xff\xd8\xff') and data.endswith(b'\xff\xd9')


def test_loopback_live_player():
    """Keep a synthetic TCP RTSP feed open beyond the ordinary 15s preview window."""
    sample=subprocess.check_output(['ffmpeg','-loglevel','error','-f','lavfi','-i','color=c=blue:s=160x120:r=10',
        '-frames:v','1','-c:v','libx264','-preset','ultrafast','-tune','zerolatency','-f','h264','pipe:1'])
    feed=SCRIPT.split("    result=capture_run")[0].replace("range(32):", "range(220):\n                    time.sleep(.1)")
    feed+="""
    count=0
    def publish(name, **kwargs):
        nonlocal count
        if name!='gateway.preview':
            return operation(name,**kwargs)
        jpeg=base64.b64decode(kwargs['content'])
        assert Image.open(io.BytesIO(jpeg)).size==(160,120)
        count+=1
        return {'published':True}
    result=capture_run({'arguments':{'device':'10.1.2.3','stream':'stream2'},'preview_card':True},publish)
    return dict(result=result,count=count)
"""
    image=os.environ.get('MEDIA_TEST_IMAGE','llm-gateway-key-runner:bounded')
    source=(Path(__file__).resolve().parents[1]/'examples/rtsp-live/scripts/rtsp_live.py').read_text()
    job=dict(files=[dict(path='rtsp_live.py',source=source),dict(path='demo.py',source=feed)],input=dict(sample=base64.b64encode(sample).decode()),
             private_input=True,bridge=True)
    args=tc.limits('marui-live-test-'+os.urandom(5).hex(),'media-check',tc.NETWORK,direct=False)
    assert args[args.index('--network')+1]=='none'
    cmd=['docker','run','--rm',*args,'--user','65534:65534','--entrypoint','/usr/bin/python3',image,
         '-ISB','-u','-c','DIRECT=True\n'+tc.NETWORK_GUARD+'\n'+tc.WORKER]
    data=tc.canonical(job)+b'\n'+tc.canonical(dict(username='fixture',password='demo-only'))+b'\n'
    output=json.loads(subprocess.check_output(cmd,input=data,timeout=40))["result"]
    assert output["count"]>37,output
