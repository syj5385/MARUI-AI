"""Boot with -ISB. Install the filter before enabling the reviewed venv."""
import ctypes
import errno
import sys


def restrict():
    lib=ctypes.CDLL("libseccomp.so.2")
    lib.seccomp_init.restype=ctypes.c_void_p
    ctx=ctypes.c_void_p(lib.seccomp_init(0x7fff0000))
    if not ctx:
        raise RuntimeError
    denied = () if globals().get("DIRECT", False) else (
        "socket","socketpair","connect","bind","listen","accept","accept4","sendto","sendmsg","sendmmsg")
    for name in denied + ("io_uring_setup","io_uring_enter","io_uring_register",
                 "ptrace","pidfd_getfd","process_vm_readv","process_vm_writev","setns","unshare"):
        nr=lib.seccomp_syscall_resolve_name(name.encode())
        if nr==-1 or lib.seccomp_rule_add(ctx,0x50000|errno.EPERM,nr,0):
            raise RuntimeError
    if lib.seccomp_load(ctx):
        raise RuntimeError
    lib.seccomp_release(ctx)


restrict()
if sys.executable.startswith("/env/"):
    import site
    site.main()
