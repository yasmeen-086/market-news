# Market News Assistant

A local, rules-based Python API for a fictional news feed. It groups reports into events, keeps the underlying quotes and article IDs, and handles follow-up questions by session.

## Quick start

Use Python 3.11 or newer from the repository root. No dependencies or keys are required. To run the supplied feed handler and API together, execute the public checker and shut both down, use

```sh
python3 smoke.py
```

Keep ports 8000 and 9000 free for this command. The feed deliberately returns errors and pauses. A successful run takes several seconds and includes retry logs.

To keep **just the API** running alongside an existing assessment feed, use

```sh
python3 server.py
```

To run **both services continuously**, use `docker compose up --build`. The containers share a network namespace so the API can reach the feed at localhost. Alternatively run `python3 feed/server.py` and `python3 server.py` in separate terminals. The supplied feed binds all interfaces when run directly. Use a trusted local network.

Once both are running, ingest before asking questions. The public checker also does this, but starts with a reset.

```sh
curl -s http://localhost:8000/ingest -H 'Content-Type: application/json' -d '{"feed_url":"http://localhost:9000"}'
curl -s http://localhost:8000/companies/KOVM/timeline
curl -s http://localhost:8000/chat -H 'Content-Type: application/json' -d '{"session_id":"demo","message":"What happened to Kovrin?"}'
curl -s http://localhost:8000/chat -H 'Content-Type: application/json' -d '{"session_id":"demo","message":"Is it good or bad?"}'
```

The sample recall should appear once with value 21000 and three article IDs. The follow-up should include both the negative recall and positive order news. See [API contract](API_CONTRACT.md) for the five endpoints.

## How a request works

1. [ingest.py](ingest.py) reads the company directory and all pages using the demo header. It retries transient errors, timeouts, malformed JSON and rate limits. It stages the highest valid version of each ID, including withdrawals. A missing ID is represented by null in the rejected list. Only local HTTP hosts and an optional operator-configured `FEED_HOST` are accepted. Redirects are disabled.
2. [analysis.py](analysis.py) finds the longest matching company name or alias, separates company-specific clauses, then extracts a quote, tone, type, status and number. The timeline uses the first report date. A correction can change the value, and a denial can supersede a rumour. The original published reports stay available for attribution.
3. [server.py](server.py) keeps a single in-memory snapshot. A writer lock serializes ingestion and reset. Existing reads can continue during the fetch. A second lock protects rebuilding, swapping the snapshot and modifying sessions. Restarting clears all state.
4. [chat.py](chat.py) routes messages and builds replies from published evidence. A confirmation belongs to one session and expires on the next message or successful refresh. Deletion hides that company's current article versions from both views, including after replay. A newer version may appear again. Shared source records remain for other companies. Reset discards everything.

## Verification

| Command | Purpose |
|---|---|
| `python3 -m unittest -v` | Versioning, failed updates, replay, attribution and conversation state |
| `python3 evaluate.py > RESULTS.md` | Regenerate the [case-by-case report](RESULTS.md) |
| `python3 benchmark.py` | Time local chat requests on an ephemeral port |
| `python3 samples/check.py` | Exercise two already running services, resetting their data |

The public checker completed locally with 22 distinct valid IDs including one withdrawal. It rejected n011, n017 and n023. All 12 regression tests passed. The local development cases scored 34/34 for chat routing and 14/15 for article fields. These are development checks, not a hidden-test score. See [engineering notes](NOTES.md) for limitations and measurements.

This is an unauthenticated local assessment service. Do not expose it publicly. The Docker configuration is provided for convenience. The Python path was tested locally.

## Optional hosted preview

The assessment entry point remains `python3 server.py`. For a public read-only preview, `render.yaml` defines one free Python web service running `python demo.py`. It rebuilds news from the supplied fictional feed snapshot at startup. No cloud database, paid API or secrets are needed. Sessions are temporary, capped at 500, and do not authenticate users. Use a unique session ID and avoid personal information.

Visit `/` for the optional Market Wire browser interface, `/api` for sample requests, `/health` for readiness, `/companies/KOVM/timeline` for the corrected recall, or `/companies/NIMG/sentiment` for article evidence. POST `/chat` accepts the same JSON as the local API. Public ingestion, reset and deletion are disabled. Run `python3 check_demo.py` to verify these restrictions on a temporary local port. A free instance can take time to wake after inactivity.


### Browser interface

The optional demo uses static HTML, CSS, JavaScript and an original SVG illustration in `web/`. No frontend build, external fonts or model account are required. Start `python3 demo.py` and open http://localhost:10000 on the same machine. The demo binds all interfaces for Render. For local-only access use `python3 -c 'from demo import make_demo; make_demo(port=10000).serve_forever()'`.

The browser reads `/briefing` for published events, source metadata and per-company quotes. It sorts by the latest report date and counts the tone of the last report for each company event. This differs from the chat summary, which considers all article labels. Use the bookmark buttons to save stories in the current browser. Refreshing the page starts a new chat. The API explorer sends example requests to the public endpoints. Run the original local entry point for full assessment behavior.
