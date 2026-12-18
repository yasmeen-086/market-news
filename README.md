# Market Wire · Market News Assistant

[Open the live demo](https://market-news-assistant.onrender.com/) · [API contract](API_CONTRACT.md) · [Evaluation results](RESULTS.md) · [Engineering notes](NOTES.md)

Market Wire turns a fictional company news feed into a searchable timeline and answers questions with source quotes. The Python backend runs without third-party packages, model keys or a database.

<img align="right" width="220" src="web/scooter.svg" alt="Original illustration of a green scooter on a mountain road">

**Try the corrected recall.** Two publishers reported that Kovrin Motors recalled 12,000 scooters. A later correction raised the figure to **21,000**. Open [the timeline](https://market-news-assistant.onrender.com/companies/KOVM/timeline) to see one recall with all three source IDs. In the demo, choose **Read the story** to see the correction alongside the original reports.

In **Ask the desk**, try “What happened to Kovrin?” followed by “Is it good or bad?” The second question uses the company from the first. Try “Zentara” to see how the assistant handles an ambiguous name.

<br clear="right">

## Choose how to run it

| Goal | Command from the repository root | What to expect |
|---|---|---|
| Run the supplied assessment checker | `python3 smoke.py` | Starts the feed and full API, runs the checker and stops both servers |
| Keep the full API and feed running | `docker compose up --build` | API on port 8000 and feed on port 9000 |
| Explore the browser interface locally | `python3 demo.py` | Open [localhost:10000](http://localhost:10000) to browse the bundled snapshot |

For the Python commands, use **Python 3.11 or newer**. To get the project, run

```sh
git clone https://github.com/yasmeen-086/market-news.git
cd market-news
```

The checker needs ports 8000 and 9000 free. The supplied feed deliberately returns errors, delays a response and sends broken JSON. Retry messages are expected. On the supplied dataset, ingestion stores 22 distinct valid IDs including one withdrawal and rejects `n011`, `n017` and `n023`.

## Full assessment API

Without Docker, run `python3 feed/server.py` in one terminal and `python3 server.py` in another. If the assessment feed is already running, start only `server.py`. The supplied feed listens on all interfaces when run directly. Use a trusted local network.

In a separate terminal, ingest the feed before asking questions. Reuse the session ID for follow-ups.

```sh
curl -sS http://localhost:8000/ingest \
  -H 'Content-Type: application/json' \
  -d '{"feed_url":"http://localhost:9000"}'

curl -sS http://localhost:8000/companies/KOVM/timeline

curl -sS http://localhost:8000/chat \
  -H 'Content-Type: application/json' \
  -d '{"session_id":"demo","message":"What happened to Kovrin?"}'

curl -sS http://localhost:8000/chat \
  -H 'Content-Type: application/json' \
  -d '{"session_id":"demo","message":"Is it good or bad?"}'
```

The first timeline event should look like this.

```json
{
  "event_type": "recall",
  "status": "confirmed",
  "value": 21000,
  "date": "2026-11-03",
  "article_ids": ["n003", "n005", "n008"]
}
```

| Endpoint | Local assessment API | Public demo |
|---|---|---|
| `POST /reset` | Clears data and sessions | Disabled |
| `POST /ingest` | Collects and reconciles all feed pages | Disabled |
| `GET /companies/{ticker}/timeline` | Returns events and source IDs | [Try KOVM](https://market-news-assistant.onrender.com/companies/KOVM/timeline) |
| `GET /companies/{ticker}/sentiment` | Returns company-specific labels and quotes | [Try NIMG](https://market-news-assistant.onrender.com/companies/NIMG/sentiment) |
| `POST /chat` | Answers questions and supports confirmed deletion | Questions and comparisons only |

**Keep the full assessment API local.** It has no authentication. A confirmed deletion changes the shared company view for all sessions. The [API contract](API_CONTRACT.md) describes the request and response formats.

## Browser demo

The [hosted preview](https://market-news-assistant.onrender.com/) loads six fictional companies from the bundled feed at startup. The free Render instance may take a moment to wake after inactivity.

- **Briefing** lets you search headlines and evidence, filter by company or sentiment, and inspect the source quotes for each event.
- **Companies** and **Compare** show individual timelines and side-by-side coverage.
- **Saved** keeps bookmarks in the current browser. Refreshing the page starts a new conversation.
- **Ask the desk** supports follow-ups, common typos and selected Hinglish phrases. It declines investment advice.
- **API** runs sample requests and displays the returned JSON.

The briefing sorts events by **latest report date** and counts the sentiment of the latest report for each company event. The timeline API preserves the **first report date**. Chat considers all available article labels when summarizing sentiment.

[demo.py](demo.py) serves the [browser files](web/), [feed snapshot](https://market-news-assistant.onrender.com/briefing), [API examples](https://market-news-assistant.onrender.com/api) and [health check](https://market-news-assistant.onrender.com/health). There is no frontend build step. [render.yaml](render.yaml) specifies one free Python web service with manual deployments. The demo keeps up to 500 temporary sessions. Session IDs do not authenticate users, so avoid entering personal information.

## How the backend works

1. **Collect reports.** [ingest.py](ingest.py) follows cursors, retries transient failures and respects numeric Retry-After values within a bounded budget. It keeps the highest valid version of each article ID, including withdrawals, so replaying older pages cannot restore withdrawn stories.
2. **Build company views.** [analysis.py](analysis.py) links names and aliases to tickers, extracts supporting text and groups related reports. A correction can replace a figure while preserving its sources. A denial can update a rumour.
3. **Serve a consistent snapshot.** [server.py](server.py) stages each refresh before replacing the current data. A failed fetch leaves the last successful snapshot available. Restarting the local API clears its in-memory state.
4. **Answer questions.** [chat.py](chat.py) uses deterministic rules to route messages and maintain context per session. A pending deletion must be confirmed on the next turn. It hides the company's current article versions while preserving shared evidence for other companies. A later version can reappear.

## Tests and limitations

| Check | Command | Recorded result |
|---|---|---|
| Regression tests | `python3 -m unittest -v` | 12/12 passed |
| Chat routing | `python3 evaluate.py` | 34/34 for intent, tickers and confirmation |
| Article analysis | `python3 evaluate.py` | 14/15 for attribution, type, status, value and tone |
| Public demo safeguards | `python3 check_demo.py` | Verifies the page, chat, evidence and blocked mutations locally |
| Local latency | `python3 benchmark.py` | 400 timed loopback requests after 20 warm-ups |

Run `python3 samples/check.py` against an already running feed and API only if you are ready to **reset the local data**. To regenerate the [case-by-case report](RESULTS.md), run `python3 evaluate.py --markdown > RESULTS.md`.

The scores come from development cases. The missed article describes two contracts worth 7 and 9 crore. The extractor returns the first amount, while the case expects 16. Summing every number would also risk adding an old figure to its correction. Other limitations include false merges between similar events and incomplete language coverage.

See [NOTES.md](NOTES.md) for design trade-offs, AI assistance, measured latency, cost and scaling to 100,000 articles.
