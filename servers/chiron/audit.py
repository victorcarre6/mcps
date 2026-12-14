"""Audit logging des appels de tools — JSON-lines sur **stderr** (capté par `docker logs`/journald).

Chaque appel d'un tool décoré par ``@audited`` émet une ligne JSON :
``{ts, tool, args (tronqués), outcome: OK|ERROR, ms, error?}``.

- **stderr** : stdout appartient au protocole MCP en transport stdio ; pas de fichier à gérer
  (rotation = log driver Docker/journald).
- **args tronqués** : valeurs string coupées à ``_MAX`` car (le texte des requêtes n'est pas
  stocké en entier).
- **thread-safe** : via ``logging`` (StreamHandler), adapté au serveur HTTP concurrent.

Lecture : ``docker logs chiron`` (ou ``journalctl``), filtrable en JSON (`jq`).
"""
from __future__ import annotations

import functools
import json
import logging
import sys
import time
from datetime import datetime, timezone

_MAX = 80  # troncature des valeurs string dans args


class _StderrHandler(logging.Handler):
    """Écrit sur le `sys.stderr` **courant** (résolu à l'émission → capturable en test ;
    thread-safe via le lock interne de `logging`)."""

    def emit(self, record: logging.LogRecord) -> None:
        try:
            sys.stderr.write(self.format(record) + "\n")
            sys.stderr.flush()
        except Exception:  # noqa: BLE001
            self.handleError(record)


_log = logging.getLogger("chiron.audit")
if not _log.handlers:
    _handler = _StderrHandler()
    _handler.setFormatter(logging.Formatter("%(message)s"))
    _log.addHandler(_handler)
    _log.setLevel(logging.INFO)
    _log.propagate = False


def _trunc(value):
    """Tronque les valeurs string (et listes) pour ne pas stocker le contenu entier."""
    if isinstance(value, str):
        return value if len(value) <= _MAX else value[:_MAX] + "…"
    if isinstance(value, (list, tuple)):
        return [_trunc(v) for v in value[:10]]
    return value


def _emit(tool: str, args: dict, outcome: str, ms: float, error: str | None = None) -> None:
    entry = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "tool": tool,
        "args": {k: _trunc(v) for k, v in (args or {}).items()},
        "outcome": outcome,        # OK | ERROR
        "ms": round(ms, 1),
    }
    if error:
        entry["error"] = error[:200]
    _log.info(json.dumps(entry, ensure_ascii=False, default=str))


def audited(fn):
    """Décorateur : logge chaque appel de `fn` (à placer SOUS `@mcp.tool`).

    `functools.wraps` préserve nom/docstring/annotations → FastMCP garde le schéma du tool.
    """
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        t0 = time.perf_counter()
        outcome, error = "OK", None
        try:
            return fn(*args, **kwargs)
        except Exception as exc:  # noqa: BLE001 — on logge puis on relaie
            outcome, error = "ERROR", repr(exc)
            raise
        finally:
            _emit(fn.__name__, kwargs, outcome, (time.perf_counter() - t0) * 1000, error)
    return wrapper
