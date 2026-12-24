"""Bounded per-session ERP access. No client-controlled paths, URLs or executables."""
from __future__ import annotations

from collections import OrderedDict
from threading import RLock, Timer
import secrets
from time import monotonic
from trial import Trial, configure
from brief import current_brief
from local_server import TTL, serve

_SESSIONS = OrderedDict()
_LOCK = RLock()
_LIMIT = 16


def _expire():
    with _LOCK:
        now = monotonic()
        for session, (deadline, _, _) in list(_SESSIONS.items()):
            if deadline <= now:
                _remove(session)


def _remove(session):
    entry = _SESSIONS.pop(session, None)
    if entry:
        entry[2].close()


def _sweep():
    _expire()
    timer = Timer(60, _sweep)
    timer.daemon = True
    timer.start()


def dispatch(path, data, session):
    if not session:
        raise PermissionError("No session")
    with _LOCK:
        _expire()
        if path == "/api/run":
            config = configure(data)
            run = Trial(config)
            token = secrets.token_hex(16)
            _remove(session)
            while len(_SESSIONS) >= _LIMIT:
                _remove(next(iter(_SESSIONS)))
            _SESSIONS[session] = (monotonic()+TTL, token, run)
            return run.score() | {"run": token}
        if session not in _SESSIONS:
            raise PermissionError("Run expired")
        deadline, token, run = _SESSIONS[session]
        if data.get("run") != token:
            raise PermissionError("Stale run")
        fields = set(data) - {"run"}
        if path == "/api/forget" and not fields:
            _remove(session)
            return {"forgotten": True}
        if path == "/api/export" and not fields:
            return run.export()
        if path == "/api/brief" and fields == {"tenant"}:
            return current_brief(run, data["tenant"])
        if path == "/api/price" and fields == {"prices"}:
            run.prices_from(data["prices"])
        elif path == "/api/challenge" and fields == {"tenant", "key", "expected", "reason"}:
            run.challenge(data["tenant"], data["key"], data["expected"], data["reason"])
        elif fields == {"tenant", "key"}:
            if path == "/api/inspect":
                return run.inspect(data["tenant"], data["key"])
            if path == "/api/replay":
                return run.counterfactual(data["tenant"], data["key"])
            raise ValueError("Unknown record operation")
        else:
            raise ValueError("Unknown operation or unexpected fields")
        # A stale tab must not overwrite a later challenge or erase the new run.
        next_token = secrets.token_hex(16)
        _SESSIONS[session] = (deadline, next_token, run)
        return run.score() | {"run": next_token}


def end_session(session):
    with _LOCK:
        _remove(session)


dispatch.end_session = end_session


if __name__ == "__main__":
    _sweep()
    serve(8715, dispatch)
