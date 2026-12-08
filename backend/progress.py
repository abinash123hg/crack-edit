"""Thread-safe, in-memory progress tracking for long-running analyze/render jobs.

A progress id is created per request by the frontend and sent via the
``X-Progress-Id`` request header.  A pure-ASGI middleware (see
``ProgressMiddleware``) copies that header into a contextvar so any code
running during the request can call :func:`report` without threading ids
through every function signature.
"""

from __future__ import annotations

import asyncio
import contextvars
import json
import subprocess
import threading
import time
from typing import Any, AsyncIterator, Iterator

# ---------------------------------------------------------------------------
# In-memory store
# ---------------------------------------------------------------------------

_STORE: dict[str, dict[str, Any]] = {}
_LOCK = threading.RLock()

# Contextvar holding the progress id for the current request (if any).
_PROGRESS_ID: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "progress_id", default=None
)


def _now() -> float:
    return time.time()


def _ensure(pid: str) -> dict[str, Any]:
    with _LOCK:
        if pid not in _STORE:
            _STORE[pid] = {
                "id": pid,
                "started_at": _now(),
                "stage": "Queued",
                "pct": 0,
                "msg": "",
                "done": False,
                "error": None,
                "logs": [],
                "subscribers": [],
            }
        return _STORE[pid]


def get_progress(pid: str) -> dict[str, Any] | None:
    with _LOCK:
        entry = _STORE.get(pid)
        if entry is None:
            return None
        # Shallow copy for safe reading.
        return {
            "id": entry["id"],
            "started_at": entry["started_at"],
            "stage": entry["stage"],
            "pct": entry["pct"],
            "msg": entry["msg"],
            "done": entry["done"],
            "error": entry["error"],
            "logs": list(entry["logs"]),
        }


def report(
    stage: str,
    pct: int | float = 0,
    msg: str = "",
    *,
    done: bool = False,
    error: str | None = None,
) -> None:
    """Record a progress update for the current request's progress id.

    Safe to call from any thread; no-op when no progress id is active.
    """
    pid = _PROGRESS_ID.get()
    if not pid:
        return
    entry = _ensure(pid)
    pct = max(0, min(100, int(pct)))
    log_line = {
        "ts": _now(),
        "stage": stage,
        "pct": pct,
        "msg": msg,
        "done": bool(done or (error is not None)),
        "error": error,
    }
    with _LOCK:
        entry["stage"] = stage
        entry["pct"] = pct
        if msg:
            entry["msg"] = msg
        entry["logs"].append(log_line)
        # keep log bounded
        if len(entry["logs"]) > 500:
            entry["logs"] = entry["logs"][-500:]
        if done:
            entry["done"] = True
            entry["pct"] = 100
        if error:
            entry["error"] = error
            entry["done"] = True
        # notify subscribers (SSE)
        for q in list(entry.get("subscribers", [])):
            try:
                q.put_nowait(log_line)
            except Exception:
                pass


def _subscribe(pid: str) -> asyncio.Queue:
    entry = _ensure(pid)
    q: asyncio.Queue = asyncio.Queue()
    with _LOCK:
        entry["subscribers"].append(q)
    return q


def _unsubscribe(pid: str, q: asyncio.Queue) -> None:
    with _LOCK:
        entry = _STORE.get(pid)
        if entry is not None and q in entry.get("subscribers", []):
            entry["subscribers"].remove(q)


async def stream_progress(pid: str) -> AsyncIterator[str]:
    """Async generator yielding SSE-formatted events."""
    entry = _ensure(pid)
    # Replay existing logs first.
    with _LOCK:
        backlog = list(entry["logs"])
        already_done = entry["done"]
        last_error = entry["error"]
    for line in backlog:
        yield _format_event(line, done=bool(line.get("done")), error=line.get("error"))
    # If already done and no final event was in backlog, emit one.
    if already_done and not any(l.get("done") for l in backlog):
        yield _format_event(
            {"ts": _now(), "stage": entry["stage"], "pct": 100, "msg": entry["msg"], "done": True, "error": last_error},
            done=True,
            error=last_error,
        )
        return
    if already_done:
        return

    q = _subscribe(pid)
    try:
        while True:
            try:
                line = await asyncio.wait_for(q.get(), timeout=15.0)
            except asyncio.TimeoutError:
                yield ": heartbeat\n\n"
                with _LOCK:
                    e = _STORE.get(pid)
                    if e is not None and e.get("done"):
                        yield _format_event(
                            {"ts": _now(), "stage": e["stage"], "pct": e["pct"], "msg": e["msg"], "done": True, "error": e.get("error")},
                            done=True,
                            error=e.get("error"),
                        )
                        break
                continue
            line_done = bool(line.get("done"))
            line_error = line.get("error")
            yield _format_event(line, done=line_done, error=line_error)
            if line_done:
                break
    finally:
        _unsubscribe(pid, q)


def _format_event(line: dict[str, Any], *, done: bool, error: str | None) -> str:
    payload = {
        "ts": line.get("ts"),
        "stage": line.get("stage"),
        "pct": line.get("pct"),
        "msg": line.get("msg"),
        "done": done,
        "error": error,
    }
    return "data: " + json.dumps(payload) + "\n\n"


# ---------------------------------------------------------------------------
# Pure-ASGI middleware
# ---------------------------------------------------------------------------


class ProgressMiddleware:
    """Reads X-Progress-Id header into a contextvar for the request lifetime."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return
        headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope.get("headers", [])}
        pid = (headers.get("x-progress-id") or "").strip()
        token = None
        if pid:
            _ensure(pid)
            token = _PROGRESS_ID.set(pid)
        try:
            await self.app(scope, receive, send)
        finally:
            if token is not None:
                _PROGRESS_ID.reset(token)


# ---------------------------------------------------------------------------
# run_ffmpeg
# ---------------------------------------------------------------------------


def run_ffmpeg(
    cmd: list[str],
    duration: float,
    stage: str,
    pct_from: int | float = 0,
    pct_to: int | float = 100,
) -> subprocess.CompletedProcess[str]:
    """Run an ffmpeg command, reporting real progress from out_time_us."""
    require_binary_local = None
    try:
        from .core.media import require_binary

        require_binary("ffmpeg")
    except Exception:
        pass

    cmd = list(cmd)
    # Insert progress flags before the final output path.
    if cmd and not any(c == "-progress" for c in cmd):
        cmd = cmd[:-1] + ["-progress", "pipe:1", "-nostats"] + [cmd[-1]]

    pct_from = float(pct_from)
    pct_to = float(pct_to)
    span = pct_to - pct_from

    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    stderr_lines: list[str] = []
    # Read stdout for progress lines.
    assert proc.stdout is not None
    for raw in proc.stdout:
        line = raw.strip()
        if "=" in line:
            key, _, value = line.partition("=")
            key = key.strip()
            value = value.strip()
            if key == "out_time_us":
                try:
                    us = int(value)
                except ValueError:
                    continue
                if duration and duration > 0:
                    frac = us / (duration * 1_000_000.0)
                    frac = max(0.0, min(1.0, frac))
                    pct = pct_from + span * frac
                    report(stage, pct, f"{stage} {int(pct)}%")
            elif key == "progress" and value == "end":
                report(stage, pct_to, f"{stage} done")
    proc.wait()
    if proc.stderr is not None:
        stderr_lines = proc.stderr.read().splitlines()
    if proc.returncode != 0:
        detail = "\n".join(stderr_lines)[-1800:] or "ffmpeg failed"
        from .core.media import MediaError

        raise MediaError(detail)
    # stdout capture not needed
    return subprocess.CompletedProcess(cmd, proc.returncode, "", "\n".join(stderr_lines))


# FastAPI router
# ---------------------------------------------------------------------------

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse

router = APIRouter()


@router.get("/api/progress/{pid}")
def progress_json(pid: str):
    data = get_progress(pid)
    if data is None:
        raise HTTPException(status_code=404, detail="Unknown progress id")
    return data


@router.get("/api/progress/{pid}/stream")
async def progress_stream(pid: str):
    _ensure(pid)

    async def event_gen():
        async for chunk in stream_progress(pid):
            yield chunk

    return StreamingResponse(event_gen(), media_type="text/event-stream")
