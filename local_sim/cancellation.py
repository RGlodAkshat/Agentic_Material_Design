"""Per-job cancellation and PID-scoped native process cleanup.

The context is local to the worker thread, preserving the public solver API.
Cancellation never targets executables by name or touches another job's process.
"""
from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
import os
import signal
import subprocess
import threading


class CancelledError(RuntimeError):
    pass


class CancellationConflict(RuntimeError):
    """The requested cancellation cannot change an already terminal run."""


class CancellationToken:
    def __init__(self):
        self.event = threading.Event()
        self.lock = threading.RLock()
        self.finished = False
        self.reason = "Cancelled by the user. Saved inputs and diagnostic logs are retained."

    def request(self):
        with self.lock:
            if self.finished:
                return False
            self.event.set()
            return True

    def check(self):
        if self.event.is_set():
            raise CancelledError(self.reason)

    def commit(self, callback):
        """Serialize the final completion decision with a cancellation request."""
        with self.lock:
            self.check()
            value = callback()
            self.finished = True
            return value


_current = ContextVar("simulation_cancellation", default=None)


@contextmanager
def cancellation_scope(token):
    binding = _current.set(token)
    try:
        yield token
    finally:
        _current.reset(binding)


def current_token():
    return _current.get()


def check_cancelled():
    token = current_token()
    if token is not None:
        token.check()


def commit_completion(callback):
    token = current_token()
    return token.commit(callback) if token is not None else callback()


def terminate_process_tree(process):
    """Wait until this process tree has stopped before returning to the worker."""
    if process.poll() is not None:
        return
    if os.name == "nt":
        # /PID scopes the operation to the process we launched; /T includes its
        # descendants. No shell or process-name matching is used.
        result = subprocess.run(["taskkill.exe", "/PID", str(process.pid), "/T", "/F"],
                                capture_output=True, timeout=15,
                                creationflags=subprocess.CREATE_NO_WINDOW)
        if result.returncode and process.poll() is None:
            raise RuntimeError(f"Could not stop native process tree PID {process.pid}: {result.stderr.decode(errors='replace')}")
    else:
        try:
            os.killpg(process.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        try:
            process.wait(timeout=1)
        except subprocess.TimeoutExpired:
            pass
        # The group may retain descendants even after its leader has exited.
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    process.wait(timeout=15)


def run_process(command, *, cwd, env, stdout, stderr):
    """Run one isolated native process, checking this worker's token every 0.1 s."""
    check_cancelled()
    kwargs = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {"start_new_session": True}
    with subprocess.Popen(command, cwd=cwd, env=env, stdout=stdout, stderr=stderr, **kwargs) as process:
        try:
            while True:
                check_cancelled()
                try:
                    result = process.wait(timeout=.1)
                    break
                except subprocess.TimeoutExpired:
                    continue
            check_cancelled()
            return subprocess.CompletedProcess(command, result)
        except BaseException:
            terminate_process_tree(process)
            raise
