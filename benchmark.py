"""Loopback HTTP timing, including JSON encoding and a new connection per request."""
import json
import statistics
from threading import Thread
from time import perf_counter
from unittest.mock import patch
from urllib.request import Request, urlopen

from evaluate import fixture
from server import Handler, make_server

messages = ["Drift news", "Is it good or bad?", "Compare LV and LP", "Should I buy Peak?"]
times = []
with make_server(port=0) as api, patch.object(Handler, "log_message"):
    api.state = fixture()
    Thread(target=api.serve_forever, daemon=True).start()
    try:
        for i in range(420):
            start = perf_counter()
            payload = json.dumps(dict(session_id="bench", message=messages[i % len(messages)]))
            req = Request(f"http://127.0.0.1:{api.server_port}/chat", data=payload.encode(),
                          headers={"Content-Type": "application/json"})
            with urlopen(req, timeout=5) as response:
                result = json.load(response)
            if i >= 20:
                times.append(1000 * (perf_counter() - start))
    finally:
        api.shutdown()
print(f"n={len(times)} median={statistics.median(times):.3f} ms p95={sorted(times)[379]:.3f} ms")
