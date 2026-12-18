"""Local JSON API. A failed ingest never replaces the readable snapshot."""
import json
import os
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Lock
from urllib.parse import unquote, urlsplit

from analysis import Directory, build
from chat import answer
from ingest import FeedError, collect


class State:
    def __init__(self):
        self.lock = Lock()
        self.writer = Lock()
        self.reset()

    def reset(self):
        with self.writer, self.lock:
            self.directory = Directory([])
            self.records = {}
            self.deleted = {}
            self.sessions = {}
            self.events, self.articles = {}, {}
        return {"status": "ok"}

    def ingest(self, base):
        with self.writer:
            companies, records, rejected = collect(base, self.records)
            directory = Directory(companies)
            with self.lock:
                events, articles = build(directory, records, self.deleted)
                self.directory, self.records = directory, records
                self.events, self.articles = events, articles
                for session in self.sessions.values():
                    # Candidate tickers belong to the previous directory.
                    session.pop("choices", None)
                    session.pop("pending", None)
                    if not all(t in events for t in session.get("last", [])):
                        session.clear()
            return {"stored": len(records), "rejected": rejected}

    def delete(self, ticker):
        removed = self.deleted.setdefault(ticker, {})
        for article in self.articles[ticker]:
            ident = article["article_id"]
            removed[ident] = self.records[ident].get("version", 1)
        self.events[ticker], self.articles[ticker] = [], []

    def chat(self, session_id, message):
        with self.lock:
            return answer(self, self.sessions.setdefault(session_id, {}), message)


class Handler(BaseHTTPRequestHandler):
    def send_json(self, payload, status=200):
        data = json.dumps(payload, ensure_ascii=True).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        match = re.fullmatch(r"/companies/([^/]+)/(timeline|sentiment)", urlsplit(self.path).path)
        if not match:
            return self.send_json({"error": "unknown route"}, 404)
        ticker = unquote(match[1]).upper()
        state = self.server.state
        with state.lock:
            if match[2] == "timeline":
                result = dict(ticker=ticker, events=state.events.get(ticker, []))
            else:
                result = dict(ticker=ticker, articles=state.articles.get(ticker, []))
        self.send_json(result)

    def do_POST(self):
        state = self.server.state
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 <= size <= 16384:
                raise ValueError
            data = json.loads(self.rfile.read(size)) if size else {}
            if not isinstance(data, dict):
                raise ValueError
            if self.path == "/reset":
                result = state.reset()
            elif self.path == "/ingest":
                url = data["feed_url"]
                if not isinstance(url, str):
                    raise ValueError
                result = state.ingest(url)
            elif self.path == "/chat":
                sid, message = data["session_id"], data["message"]
                if not all(isinstance(v, str) and v.strip() for v in (sid, message)):
                    raise ValueError
                if len(sid) > 128 or len(message) > 1000:
                    raise ValueError
                result = state.chat(sid, message)
            else:
                return self.send_json({"error": "unknown route"}, 404)
        except FeedError as err:
            return self.send_json({"error": str(err)}, 502)
        except (ValueError, KeyError, TypeError, RecursionError):
            return self.send_json({"error": "invalid request or feed data"}, 400)
        self.send_json(result)


def make_server(host="127.0.0.1", port=8000):
    server = ThreadingHTTPServer((host, port), Handler)
    server.state = State()
    return server


if __name__ == "__main__":
    with make_server(os.getenv("BIND_HOST", "127.0.0.1")) as server:
        server.serve_forever()
