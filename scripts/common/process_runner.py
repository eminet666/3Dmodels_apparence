"""
process_runner.py
Exécution asynchrone de commandes (CLI ou blender.exe --background)
avec diffusion ligne par ligne vers une queue thread-safe.
"""

from __future__ import annotations

import os
import queue
import subprocess
import threading
import time
from dataclasses import dataclass
from typing import Callable, Sequence


@dataclass(frozen=True)
class LogEvent:
    kind: str  # "stdout" | "stderr" | "info" | "exit"
    text: str
    return_code: int | None = None


class ProcessRunner:
    def __init__(self) -> None:
        self._proc: subprocess.Popen[str] | None = None
        self._thread: threading.Thread | None = None
        self._stop_requested = False

    @property
    def is_running(self) -> bool:
        return self._proc is not None and self._proc.poll() is None

    def start(
        self,
        cmd: Sequence[str],
        out_queue: queue.Queue[LogEvent],
        cwd: str | os.PathLike[str] | None = None,
        extra_env: dict[str, str] | None = None,
    ) -> None:
        if self.is_running:
            raise RuntimeError("Un processus est déjà en cours.")

        self._stop_requested = False
        env = os.environ.copy()
        env["PYTHONUNBUFFERED"] = "1"
        if extra_env:
            env.update(extra_env)

        creation_flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0

        out_queue.put(LogEvent("info", f"$ {' '.join(cmd)}"))

        self._proc = subprocess.Popen(
            list(cmd),
            cwd=str(cwd) if cwd else None,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
            creationflags=creation_flags,
        )

        self._thread = threading.Thread(
            target=self._reader_loop,
            args=(self._proc, out_queue),
            daemon=True,
        )
        self._thread.start()

    def _reader_loop(
        self, proc: subprocess.Popen[str], out_queue: queue.Queue[LogEvent]
    ) -> None:
        try:
            if proc.stdout is not None:
                for line in proc.stdout:
                    out_queue.put(LogEvent("stdout", line.rstrip("\r\n")))
        finally:
            code = proc.wait()
            status = "arrêté" if self._stop_requested else f"code {code}"
            out_queue.put(LogEvent("exit", f"[Fin — {status}]", return_code=code))
            self._proc = None

    def stop(self, grace_seconds: float = 2.0) -> None:
        proc = self._proc
        if proc is None or proc.poll() is not None:
            return
        self._stop_requested = True
        proc.terminate()
        deadline = time.monotonic() + grace_seconds
        while proc.poll() is None and time.monotonic() < deadline:
            time.sleep(0.05)
        if proc.poll() is None:
            proc.kill()


def drain_queue(
    out_queue: queue.Queue[LogEvent],
    on_event: Callable[[LogEvent], None],
    max_items: int = 200,
) -> bool:
    """Consomme jusqu'à max_items événements. Retourne True si un 'exit' a été vu."""
    saw_exit = False
    for _ in range(max_items):
        try:
            ev = out_queue.get_nowait()
        except queue.Empty:
            break
        on_event(ev)
        if ev.kind == "exit":
            saw_exit = True
    return saw_exit