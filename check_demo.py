"""Run locally to verify the hosted preview with actual HTTP requests."""
import json
from threading import Thread
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from demo import make_demo


def verify(base):
    def call(path, payload=None):
        data = json.dumps(payload).encode() if payload is not None else None
        req = Request(base + path, data=data, headers={"Content-Type": "application/json"})
        with urlopen(req, timeout=10) as r:
            return json.load(r)

    def chat(text):
        return call("/chat", {"session_id": "demo-test", "message": text})

    assert call("/health") == {"status": "ok"}
    with urlopen(base + "/", timeout=10) as page:
        assert page.headers.get_content_type() == "text/html"
        assert b"Ask the desk" in page.read()
    feed = call("/briefing")
    assert len(feed["companies"]) == 6
    assert "n010" not in feed["sources"]
    assert "body" not in feed["sources"]["n008"]
    path = call("/api")["timeline"]
    before = call(path)
    assert before["events"][0]["value"] == 21000
    assert chat("Kovrin news")["intent"] == "timeline"
    assert chat("Good or bad?")["intent"] == "sentiment"
    assert chat("Delete Kovrin")["intent"] == "refuse"
    assert chat("yes")["intent"] == "clarify"
    for endpoint in ("/reset", "/ingest"):
        try:
            call(endpoint, {})
        except HTTPError as error:
            assert error.code == 403
        else:
            raise AssertionError(endpoint)
    assert before == call(path)
    print("Public demo checks passed")


if __name__ == "__main__":
    with make_demo() as server:
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            verify(f"http://127.0.0.1:{server.server_port}")
        finally:
            server.shutdown()
