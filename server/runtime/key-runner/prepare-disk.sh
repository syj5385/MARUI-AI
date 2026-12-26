#!/bin/sh
# Called in the storage helper, with one owner's backing volume mounted at /disk.
# No runner commands execute in this container. The controller supplies whole GiB.
set -eu
gib=${1:?missing capacity}
case "$gib" in ''|*[!0-9]*|0|0*) exit 2 ;; esac
[ "$gib" -le 2147483647 ] || exit 2
size=$((gib * 1073741824))
umask 077
cd /disk
exec 9>prepare.lock
flock -x 9
if [ ! -f rootfs.ext4 ]; then
    # Replace a partial initial format only after a successful mkfs.
    truncate -s 0 rootfs.partial
    truncate -s "$size" rootfs.partial
    mkfs.ext4 -q -F -m 0 rootfs.partial
    mv rootfs.partial rootfs.ext4
fi
current=$(stat -c %s rootfs.ext4)
if [ "$current" -gt "$size" ]; then
    echo 'Reducing the disk size requires an offline copy.' >&2
    exit 3
fi
if [ -n "$(losetup -j /disk/rootfs.ext4)" ]; then
    echo 'Stop and detach the disk before preparing it.' >&2
    exit 4
fi
if [ "$current" -lt "$size" ]; then
    truncate -s "$size" rootfs.ext4
fi
# Recover any dirty journal after an unclean host reboot.
status=0
e2fsck -p rootfs.ext4 || status=$?
[ "$status" -le 1 ] || exit "$status"
# Only resize when the filesystem is smaller than the backing file (new growth or interrupted growth).
blocks=$(dumpe2fs -h rootfs.ext4 2>/dev/null | awk -F: '/^Block count:/{gsub(/ /,"",$2); print $2}')
bsize=$(dumpe2fs -h rootfs.ext4 2>/dev/null | awk -F: '/^Block size:/{gsub(/ /,"",$2); print $2}')
if [ "$current" -lt "$size" ] || [ -z "$blocks" ] || [ -z "$bsize" ] || [ $((blocks * bsize)) -lt "$size" ]; then
    status=0
    e2fsck -f -p rootfs.ext4 || status=$?
    [ "$status" -le 1 ] || exit "$status"
    resize2fs rootfs.ext4
fi
