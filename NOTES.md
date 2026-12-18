# Engineering notes

## Three decisions

1. **Retain the highest valid version, even for a withdrawal.** Dropping a withdrawn ID entirely would let an older copy revive it on the next ingest. Retaining the version also lets the service ignore duplicate pages. Equal versions keep the first valid row.
2. **Build a complete replacement snapshot.** Updating live indexes on every page would expose partial data if a later cursor failed. A staged dictionary makes rollback simple. This costs memory, loses data on process exit and blocks chat during the final rebuild. A database would be preferable for persistent use.
3. **Separate event identity from article identity.** An exact text hash misses rewrites and number corrections. The grouping rule checks company, type, recency, update language, amount and text similarity. It keeps each article as evidence. Two unrelated orders for the same amount in a fortnight can still merge. Two paraphrases without numbers may split.

## AI use and a mistake caught in review

Codex helped write the implementation, tests and documentation. At runtime, the only evaluated mode is deterministic rules. No model is called for ingestion, chat, confirmation or evaluation. No API key is read. This keeps classification reproducible and leaves state changes under explicit application control. There is no measured comparison with an LLM.

An early AI-generated rule treated any mention of revenue as financial results. It classified the loss of a banking client as results because the article described a blow to revenue. The revised rule assigns that case to other. The split-story regression test checks this on a different fictional company and checks that the second company's negative news does not contaminate the first company's approval.

## Where it fails

- The extractor sums explicitly counted lists such as two contracts worth 7 crore and 9 crore when each price is in crore and the count matches. It falls back to single-figure extraction for unsupported phrases. Mixed currencies, implicit counts and prices spread across sentences still require more context.
- A single article yields at most one event per company. The language rules miss indirect references, unusual phrasing, sarcasm and many non-English expressions. Ambiguous aliases can lose evidence. English and Romanized Hindi coverage is limited.
- Filtering instruction-like fragments can drop legitimate quotes. The important boundary is that article strings never enter the chat command handler. Replies contain untrusted text and clients should render them as plain text.
- Retry attempts are bounded. Numeric Retry-After values up to 60 seconds are supported. HTTP-date delays and permanent outages need additional handling. There is no background refresh or persistent queue.
- Session IDs are caller-supplied, with no authentication or expiry. A confirmed deletion changes the shared company view. This is logical removal, not physical erasure of source data.

## At one lakh articles

At 100,000 records, full reprocessing on each refresh, in-memory bodies, and unbounded timeline replies become expensive. A company with many unrelated stories can cause quadratic scans through prior events. Sessions also accumulate indefinitely. A practical next step is a database keyed by article ID and version, indexed company-to-article links and date-bounded event candidates. Recompute only affected groups, expire sessions, and add pagination under a versioned API. Measure memory and tail latency under concurrent ingestion before sizing workers.

## Cost and latency

A local Python 3.13 run of `python3 benchmark.py` measured **0.290 ms median** and **0.381 ms p95** for 400 sequential loopback HTTP requests after 20 warm-ups. Each request opened a new connection. The mix covered timeline, follow-up sentiment, comparison and refusal over four companies and 15 fixture records. This excludes ingestion, internet transit, concurrent load and deployment overhead. Model and paid API charges are **$0 per message**. CPU, memory and hosting costs depend on the machine.
