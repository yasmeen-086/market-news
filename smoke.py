"""Run the supplied checker against temporary local servers."""
import json
import runpy
from threading import Thread
from http.server import ThreadingHTTPServer
from pathlib import Path

from feed import server as feed
from server import make_server

feed.DATA.update(json.loads(Path("feed/data.json").read_text()))
with ThreadingHTTPServer(("127.0.0.1", 9000), feed.Handler) as upstream, make_server() as api:
    for service in (upstream, api):
        Thread(target=service.serve_forever, daemon=True).start()
    try:
        runpy.run_path("samples/check.py")
    finally:
        api.shutdown()
        upstream.shutdown()
