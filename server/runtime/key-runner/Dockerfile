ARG IMAGE_PREFIX=
FROM ${IMAGE_PREFIX}ubuntu:24.04
ARG UBUNTU_MIRROR_URL
RUN if [ -n "$UBUNTU_MIRROR_URL" ]; then sed -Ei "s@http://(archive.ubuntu.com/ubuntu|security.ubuntu.com/ubuntu|ports.ubuntu.com/ubuntu-ports)@$UBUNTU_MIRROR_URL@g" /etc/apt/sources.list.d/ubuntu.sources; fi;
RUN --mount=type=secret,id=host_ca set -e; \
    if [ -f /run/secrets/host_ca ]; then echo 'Acquire::https::CaInfo "/run/secrets/host_ca";' > /etc/apt/apt.conf.d/99marui-ca; fi; \
    apt-get update \
    && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
        e2fsprogs openssh-server ca-certificates build-essential python3 python3-venv git curl \
    && rm -rf /var/lib/apt/lists/* /etc/apt/apt.conf.d/99marui-ca /etc/ssh/ssh_host_* \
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
RUN --mount=type=secret,id=host_ca set -e; \
    if [ -f /run/secrets/host_ca ]; then echo 'Acquire::https::CaInfo "/run/secrets/host_ca";' > /etc/apt/apt.conf.d/99marui-ca; fi; \
    apt-get update \
    && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends python3-av python3-pil \
    && rm -rf /var/lib/apt/lists/* /etc/apt/apt.conf.d/99marui-ca \
    && mkdir -p /opt/marui-media \
    && ln -s /usr/lib/python3/dist-packages/av /usr/lib/python3/dist-packages/PIL /opt/marui-media/ \
    && python3 -ISB -c "import sys; sys.path.insert(0,'/opt/marui-media'); import av; from PIL import Image; av.Codec('h264','r'); av.Codec('hevc','r'); assert 'rtsp' in av.formats_available; Image.init(); assert 'JPEG' in Image.SAVE"
# The guest filesystem is seeded from this image. Only a public certificate bundle is allowed.
ARG RUNNER_CA_REVISION
RUN --mount=type=secret,id=host_ca if [ -n "$RUNNER_CA_REVISION" ]; then \
    install -m 0444 /run/secrets/host_ca /etc/ssl/certs/ca-certificates.crt; fi
LABEL local.marui.media="pyav-pillow-v1"
