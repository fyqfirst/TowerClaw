"""Network helpers: enforce default timeouts so upstream hangs never block jobs."""
from __future__ import annotations

_PATCHED = False


def apply_timeout(seconds: float = 10.0) -> None:
    global _PATCHED
    import socket

    socket.setdefaulttimeout(seconds)
    if _PATCHED:
        return
    try:
        import requests

        orig = requests.sessions.Session.request

        def patched(self, method, url, **kwargs):
            kwargs.setdefault("timeout", seconds)
            return orig(self, method, url, **kwargs)

        patched._tc_patched = True  # type: ignore[attr-defined]
        requests.sessions.Session.request = patched  # type: ignore[assignment]
        _PATCHED = True
    except Exception:
        pass
