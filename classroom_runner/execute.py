"""Entrypoint INSIDE one disposable sandbox. Never invoke on student data on the host."""
import json
import os
import resource
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

LIMIT = 65536


def stage(args, cwd, data, compile_step=False):
    def limits():
        cpu = 12 if compile_step else 2
        resource.setrlimit(resource.RLIMIT_CPU, (cpu, cpu + 1))
        size = 32 << 20 if compile_step else LIMIT + 1
        resource.setrlimit(resource.RLIMIT_FSIZE, (size, size))
        memory = (640 if compile_step else 256) << 20
        resource.setrlimit(resource.RLIMIT_AS, (memory, memory))
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))

    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        start = time.monotonic()
        proc = subprocess.Popen(args, cwd=cwd, stdin=subprocess.PIPE, stdout=out, stderr=err,
                                env={'PATH': '/usr/bin:/bin:/usr/local/bin', 'LANG': 'C.UTF-8'},
                                preexec_fn=limits, start_new_session=True)
        timeout = False
        try:
            proc.communicate(data.encode(), timeout=15 if compile_step else 4)
        except subprocess.TimeoutExpired:
            timeout = True
        finally:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            proc.wait()
        elapsed = int((time.monotonic() - start) * 1000)
        out.seek(0)
        err.seek(0)
        stdout = out.read(LIMIT + 1)
        stderr = err.read(LIMIT + 1)
        status = 'OK'
        if timeout or proc.returncode == -signal.SIGXCPU:
            status = 'TLE'
        elif len(stdout) + len(stderr) > LIMIT or proc.returncode == -signal.SIGXFSZ:
            status = 'OLE'
        elif proc.returncode:
            status = 'CE' if compile_step else 'RTE'
        return dict(status=status, stdout=stdout[:LIMIT].decode(errors='replace'),
                    stderr=stderr[:max(0, LIMIT - len(stdout))].decode(errors='replace'), wall_ms=elapsed)


def execute(source, stdin):
    with tempfile.TemporaryDirectory() as work:
        Path(work, 'main.cpp').write_text(source, encoding='utf-8')
        built = stage(['g++', '-std=c++17', '-O2', '-fmax-errors=8', 'main.cpp', '-o', 'app'], work, '', True)
        if built['status'] != 'OK':
            return built
        return stage(['./app'], work, stdin)


if __name__ == '__main__':
    job = json.load(sys.stdin)
    print(json.dumps(execute(job['source'], job['stdin']), ensure_ascii=False))
