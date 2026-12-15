"""Runs inside the owner's Ubuntu runner. Only registered network sources are accepted."""
import json
import os
import sys
from pathlib import Path
from urllib.parse import urlsplit


def main():
    sources = json.loads(Path("/workspace/.marui/streams.json").read_text())
    url = sources[sys.argv[1]]
    scheme = urlsplit(url).scheme
    if scheme not in {"rtsp", "rtsps", "http", "https"}:
        raise ValueError("unsupported stream")
    os.execvp("ffmpeg", ["ffmpeg", "-nostdin", "-loglevel", "error",
                        "-protocol_whitelist", "http,https,tcp,tls,udp,rtp,rtsp",
                        *(["-rtsp_transport", "tcp"] if scheme.startswith("rtsp") else []),
                        "-i", url, "-an", "-vf", "fps=5,scale='min(960,iw)':-2",
                        "-c:v", "mjpeg", "-q:v", "6", "-f", "mpjpeg", "pipe:1"])


if __name__ == "__main__":
    main()
