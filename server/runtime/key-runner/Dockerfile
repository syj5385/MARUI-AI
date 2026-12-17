FROM ubuntu:24.04
RUN apt-get update \
    && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
        e2fsprogs openssh-server ca-certificates build-essential python3 python3-venv git curl \
    && rm -rf /var/lib/apt/lists/* /etc/ssh/ssh_host_* \
    && mkdir -p /workspace /run/sshd \
    && sed -i 's|^root:[^:]*:|root:*:|' /etc/shadow
COPY mount-guest.py /usr/local/bin/mount-guest.py
COPY guest-command /usr/local/bin/guest-command
COPY attach-disk.sh /usr/local/bin/attach-disk
COPY prepare-disk.sh /usr/local/bin/prepare-disk
COPY sshd_config /etc/ssh/sshd_config
WORKDIR /workspace
ENTRYPOINT ["/usr/sbin/sshd", "-D", "-e", "-f", "/etc/ssh/sshd_config"]

# The isolated worker starts with -ISB. Expose just the two image-provided modules.
RUN apt-get update \
    && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends python3-av python3-pil \
    && rm -rf /var/lib/apt/lists/* \
    && mkdir -p /opt/marui-media \
    && ln -s /usr/lib/python3/dist-packages/av /usr/lib/python3/dist-packages/PIL /opt/marui-media/ \
    && python3 -ISB -c "import sys; sys.path.insert(0,'/opt/marui-media'); import av; from PIL import Image; av.Codec('h264','r'); av.Codec('hevc','r'); assert 'rtsp' in av.formats_available; Image.init(); assert 'JPEG' in Image.SAVE"
LABEL local.marui.media="pyav-pillow-v1"
