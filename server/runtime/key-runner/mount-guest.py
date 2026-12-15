"""Trusted mount setup in the runner's mount namespace, before SSH is available."""
import ctypes
import os
from contextlib import ExitStack

libc = ctypes.CDLL(None, use_errno=True)


def checked(result):
    if result != 0:
        code = ctypes.get_errno()
        raise OSError(code, os.strerror(code))


with ExitStack() as files:
    def directory(path, parent=None, regular=False):
        flags = os.O_PATH | os.O_NOFOLLOW
        if not regular:
            flags |= os.O_DIRECTORY
        fd = os.open(path, flags, dir_fd=parent)
        files.callback(os.close, fd)
        return fd

    # PID 1 is the target container's immutable sleep process. No host disks are exposed.
    ns = os.open("/proc/1/ns/mnt", os.O_RDONLY)
    files.callback(os.close, ns)
    root = os.open("/proc/1/root", os.O_PATH | os.O_DIRECTORY)
    files.callback(os.close, root)
    checked(libc.setns(ns, 0))
    os.fchdir(root)
    os.chroot(".")
    os.chdir("/")
    guest = directory("/guest")
    etc = directory("etc", guest)
    for name in ("proc", "sys", "dev", "etc/resolv.conf", "etc/hosts"):
        regular = name.startswith("etc/")
        fd = directory(name.split("/")[-1], etc if regular else guest, regular)
        import stat
        if regular and not stat.S_ISREG(os.fstat(fd).st_mode):
            raise RuntimeError("unexpected runner mount target")
        # Access targets through pinned file descriptors, including when the guest altered its directory tree.
        target = f"/proc/self/fd/{fd}".encode()
        flags = 4096 if regular else 4096 | 16384  # MS_BIND, MS_REC
        checked(libc.mount(("/" + name).encode(), target, None, flags, None))
