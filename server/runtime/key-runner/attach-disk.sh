#!/bin/sh
# Trusted one-shot storage helper. The SSH runner receives only the mounted filesystem.
set -eu
gib=$1
case "$gib" in ''|*[!0-9]*|0|0*) exit 2 ;; esac
cd /disk
# The helper has a private /dev. Materialize active loop nodes so losetup
# can match backing inode and device even after the controller restarts.
for info in /sys/block/loop*/loop/backing_file; do
    [ -f "$info" ] || continue
    node=${info%/loop/backing_file}
    node=${node##*/}
    [ -b "/dev/$node" ] || mknod "/dev/$node" b 7 "${node#loop}"
done
disk=$(losetup -j /disk/rootfs.ext4 2>/dev/null | cut -d: -f1)
if [ -n "$disk" ]; then
    [ -b "$disk" ] || mknod "$disk" b 7 "${disk#/dev/loop}"
    size=$(stat -c %s rootfs.ext4)
    requested=$((gib * 1073741824))
    [ "$requested" -ge "$size" ] || { echo "disk shrink requires offline copy" >&2; exit 3; }
    if [ "$requested" -gt "$size" ]; then
        truncate -s "$requested" rootfs.ext4
        losetup -c "$disk"
    fi
    # Recover interruption between truncate and resize, including for previously grown files.
    if [ "$(blockdev --getsize64 "$disk")" -ne "$requested" ]; then losetup -c "$disk"; fi
    mkdir -p /tmp/fs
    mount -t ext4 "$disk" /tmp/fs
    resize2fs "$disk" >&2
    umount /tmp/fs
else
    /usr/local/bin/prepare-disk "$gib" >&2
    disk=$(losetup -f)
    [ -b "$disk" ] || mknod "$disk" b 7 "${disk#/dev/loop}"
    losetup "$disk" /disk/rootfs.ext4
fi
printf '%s\n' "$disk"
