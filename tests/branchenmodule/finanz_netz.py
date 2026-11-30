"""Netz-Attrappen für die Tests des Finanzrechners: keine echten Aufrufe ins Internet."""

import json

from branchenmodule import mod_finance


class Response:
    def __init__(self, payload):
        self.payload = payload if isinstance(payload, bytes) else json.dumps(payload).encode()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return None

    def read(self):
        return self.payload


def fake_network(monkeypatch, **payloads):
    """Antwortet je nach Teil der URL (z. B. ``frankfurter``, ``range=1d``); sonst Fehler."""
    calls = []

    def urlopen(request, timeout):
        url = request if isinstance(request, str) else request.full_url
        calls.append((url, timeout))
        for marker, payload in payloads.items():
            if marker in url:
                if isinstance(payload, Exception):
                    raise payload
                return Response(payload)
        raise AssertionError(url)

    monkeypatch.setattr(mod_finance, "urlopen", urlopen)
    return calls


def meta(**values):
    return {"chart": {"result": [{"meta": values}]}}


def history_payload(stamps, closes, **values):
    result = {"timestamp": stamps, "indicators": {"quote": [{"close": closes}]}}
    if values:
        result["meta"] = values
    return {"chart": {"result": [result]}}


HISTORY = history_payload([1786345200, 1786431600, 1786518000], [179.5, None, 181.25])
