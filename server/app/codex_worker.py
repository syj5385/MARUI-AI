"""One stdio app-server per private connection, including Instant and classifiers."""
import asyncio
import json
import sqlite3
import time
from contextlib import closing
import os
from pathlib import Path

from .backend import Codex, WORKSPACE

SOCKET = "/run/marui-codex/rpc.sock"


async def pump(source, target):
    while chunk := await source.read(65536):
        target.write(chunk)
        await target.drain()


async def relay(reader, writer):
    process = None
    tasks = []
    try:
        process = await asyncio.create_subprocess_exec(
            *Codex().command, cwd=WORKSPACE, stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
        tasks = [asyncio.create_task(pump(reader, process.stdin)),
                 asyncio.create_task(pump(process.stdout, writer))]
        await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
    finally:
        writer.close()
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        if process and process.returncode is None:
            process.stdin.close()
            if process.stdout:
                drain = asyncio.create_task(process.stdout.read())
            try:
                await asyncio.wait_for(process.wait(), 3)
            except TimeoutError:
                if process.returncode is None:
                    process.kill()
                await process.wait()
            finally:
                drain.cancel()


async def check(reader, writer):
    try:
        if await Codex().verify_isolation():
            writer.write(b"ok\n")
            await writer.drain()
    finally:
        writer.close()


async def revisions(home):
    marker = Path(SOCKET + ".revision")
    previous = None
    while True:
        try:
            stat = (home / "auth.json").stat()
            value = f"{stat.st_ino}:{stat.st_mtime_ns}:{stat.st_ctime_ns}"
        except FileNotFoundError:
            value = "signed-out"
        if previous != value:
            temp = marker.with_suffix(".tmp")
            temp.write_text(value)
            temp.replace(marker)
            previous = value
        await asyncio.sleep(0.5)


def log_size(home, days, clean):
    # No filenames, SQL or text are accepted across this socket.
    path=home/"logs_2.sqlite"
    if not path.is_file() or path.is_symlink() or days not in (1,7,30,90) or type(clean) is not bool:
        return None
    cutoff=int(time.time())-days*86400
    with closing(sqlite3.connect(path.as_uri()+("?mode=rw" if clean else "?mode=ro"),uri=True,timeout=2)) as conn:
        size,eligible=conn.execute("""SELECT coalesce(sum(estimated_bytes),0),
            coalesce(sum(estimated_bytes) FILTER(WHERE ts<?),0) FROM logs""",(cutoff,)).fetchone()
        count=0
        if clean:
            count=conn.execute("DELETE FROM logs WHERE ts<?",(cutoff,)).rowcount
            conn.commit()
        return dict(bytes=size,eligible=eligible,removed=count)


async def logs(reader,writer):
    try:
        async with asyncio.timeout(8):
            args=json.loads(await reader.readline())
            result=await asyncio.to_thread(log_size,Path(os.environ["CODEX_HOME"]),args["days"],args["clean"])
            writer.write(json.dumps(result).encode()+b"\n")
            await writer.drain()
    except (sqlite3.Error,OSError,TimeoutError,ValueError,TypeError,KeyError):
        pass
    finally:
        writer.close()


async def main():
    os.umask(0o077)
    home = Path(os.environ["CODEX_HOME"])
    (home / "generated_images").mkdir(exist_ok=True)
    if not await Codex().verify_isolation():
        raise SystemExit("Codex isolation check failed")
    async with await asyncio.start_unix_server(check, SOCKET + ".check"), \
            await asyncio.start_unix_server(logs, SOCKET + ".log-size", limit=512), \
            await asyncio.start_unix_server(relay, SOCKET):
        await revisions(home)


if __name__ == "__main__":
    asyncio.run(main())
