"""Bounded binary subprocess capture, including Windows anonymous pipes.

Drain stdout and stderr concurrently. No unbounded communicate() or capture.
Only trusted command arguments are accepted by the caller. Never log payloads.
"""
import subprocess
import threading
import time


class CaptureLimit(subprocess.SubprocessError):
    pass


def bounded_run(argv, *, input, encoding, errors, capture_output, timeout, check, max_response=1200000):
    if encoding != 'utf-8' or errors != 'strict' or not capture_output or check:
        raise ValueError('Unexpected transport configuration')
    data = input.encode('utf-8', errors='strict')
    if len(data) > 512000 or not 1 <= max_response <= 1200000 or not 0 < timeout <= 240:
        raise CaptureLimit('Invalid transport bound')
    deadline = time.monotonic() + timeout
    buffers = [bytearray(), bytearray()]
    limits = [max_response, 65536]
    failed = threading.Event()
    done = [threading.Event() for _ in range(3)]
    proc = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, bufsize=0)

    def read(pipe, index):
        try:
            while not failed.is_set():
                chunk = pipe.read(min(8192, limits[index] - len(buffers[index]) + 1))
                if not chunk:
                    break
                if len(chunk) + len(buffers[index]) > limits[index]:
                    failed.set()
                    break
                buffers[index].extend(chunk)
        except (OSError, ValueError):
            failed.set()
        finally:
            try: pipe.close()
            finally: done[index].set()

    def write():
        try:
            view = memoryview(data)
            while view and not failed.is_set():
                n = proc.stdin.write(view[:8192])
                if not n:
                    raise OSError('Short pipe write')
                view = view[n:]
        except (OSError, ValueError):
            failed.set()
        finally:
            try: proc.stdin.close()
            finally: done[2].set()

    threads = [threading.Thread(target=read, args=(proc.stdout, 0), daemon=True),
               threading.Thread(target=read, args=(proc.stderr, 1), daemon=True),
               threading.Thread(target=write, daemon=True)]
    try:
        for thread in threads:
            thread.start()
        while True:
            if failed.is_set():
                raise CaptureLimit('Judge transport exceeded its bound or pipe failed')
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise subprocess.TimeoutExpired(argv, timeout)
            if all(event.is_set() for event in done) and proc.poll() is not None:
                break
            failed.wait(min(.02, remaining))
        return subprocess.CompletedProcess(argv, proc.returncode,
                    bytes(buffers[0]).decode(encoding, errors),
                    bytes(buffers[1]).decode(encoding, errors))
    finally:
        if proc.poll() is None:
            try:
                proc.kill()
            except OSError:
                pass
        try:
            proc.wait(timeout=2)
        except subprocess.TimeoutExpired:
            pass
        for thread in threads:
            if thread.ident is not None:
                thread.join(timeout=.2)
