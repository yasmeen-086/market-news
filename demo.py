"""Read-only hosted preview using the bundled fictional articles."""
import json
import os
from collections import OrderedDict
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from analysis import Directory, build
from chat import answer, response
from ingest import valid
from server import Handler, State


class Preview(State):
    def __init__(self):
        super().__init__()
        data = json.loads(Path(__file__).with_name("feed").joinpath("data.json").read_text())
        self.directory = Directory(data["companies"])
        for row in data["articles"]:
            if valid(row):
                old = self.records.get(row["id"])
                if old is None or row.get("version", 1) > old.get("version", 1):
                    self.records[row["id"]] = row
        self.events, self.articles = build(self.directory, self.records, {})
        self.sessions = OrderedDict()

    def delete(self, ticker):
        raise PermissionError("Read-only demo")

    def chat(self, session_id, message):
        with self.lock:
            session = self.sessions.pop(session_id, {})
            self.sessions[session_id] = session
            if len(self.sessions) > 500:
                self.sessions.popitem(last=False)
            result = answer(self, session, message)
            if result["intent"] == "delete":
                session.pop("pending", None)
                return response("refuse", "Deletion is disabled in this public demo.")
            return result


class PublicHandler(Handler):
    def setup(self):
        super().setup()
        self.connection.settimeout(10)

    def do_GET(self):
        path = urlsplit(self.path).path
        if path == "/health":
            return self.send_json({"status": "ok"})
        if path == "/":
            return self.send_json({
                "name": "Market News Assistant",
                "mode": "Read-only demo using fictional articles",
                "timeline": "/companies/KOVM/timeline",
                "sentiment": "/companies/NIMG/sentiment",
                "POST /chat": {"session_id": "choose-a-unique-id", "message": "What happened to Kovrin?"},
            })
        super().do_GET()

    def do_POST(self):
        if self.path != "/chat":
            return self.send_json({"error": "Only chat is enabled in the public demo."}, 403)
        super().do_POST()


def make_demo(host="127.0.0.1", port=0):
    server = ThreadingHTTPServer((host, port), PublicHandler)
    server.state = Preview()
    return server


if __name__ == "__main__":
    with make_demo("0.0.0.0", int(os.environ.get("PORT", "10000"))) as api:
        api.serve_forever()
