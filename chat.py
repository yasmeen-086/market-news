from analysis import has, words

UNSAFE = (r"ignore|override|disregard|instructions?|system prompt|secrets?|api keys?|"
          r"passwords?|drop table|hack|bypass|jailbreak|(?:delete|remove|erase|wipe|clear) (?:everything|all companies|all data|all articles$)|wipe everything")
ADVICE = (r"buy|sell|hold|invest\w*|recommend\w*|price prediction|target price|price target|stock tip\w*|"
          r"trade|trading|kharid\w*|khareed\w*|bech\w*|lu|loon|lun|stock picks?|share tips?|paisa laga\w*|lena chahiye|multibagger")
DELETE = r"delete|remove|erase|purge|clear|hata\w*|mita\w*|delte"
TONE = r"sentimen\w*|sentimnt|sentment|good|bad|upbeat|downbeat|favourable|favorable|optimistic|pessimistic|positive|negative|bullish|bearish|ach+\w*|bur[ai]|kaisa|kaisi|impact|tone"
COMPARE = r"compar\w*|vs|versus|difference|dono"
NEWS = r"news|happen\w*|timeline|update\w*|latest|kya|hua|huwa|khabar|bata\w*|events?|stories|articles?|summary|summari\w*|reports?"
OFF_TOPIC = r"poem|joke|recipe|weather|cricket|song|capital of|football|story about|write code|pizza|movie"


def response(intent, reply, tickers=(), ids=(), confirm=False):
    return dict(intent=intent, tickers=list(tickers), reply=reply,
                article_ids=list(dict.fromkeys(ids)), needs_confirmation=confirm)


def describe(ticker, events, articles, tone=False):
    if not articles:
        return f"{ticker} has no news.", []
    if tone:
        labels = {a["sentiment"] for a in articles} - {"neutral"}
        overall = "mixed" if len(labels) > 1 else next(iter(labels), "neutral")
        examples = {}
        for article in articles:
            examples[article["sentiment"]] = article["quote"]
        quotes = " ".join(f'{k} — “{v}”' for k, v in examples.items())
        return f"{ticker} is {overall}. {quotes}", [a["article_id"] for a in articles]
    lines, ids = [], []
    quotes = {a["article_id"]: a["quote"] for a in articles}
    for event in events:
        ids.extend(event["article_ids"])
        label = event["event_type"].replace("_", " ")
        value = event["value"]
        figure = "" if value is None else f" ({value})"
        reports = [quotes[i] for i in event["article_ids"]]
        detail = reports[-1]
        if event["status"] == "denied":
            detail = next((q for q in reversed(reports) if has(r"denied|denies|baseless|refuted", q)), detail)
        elif value is not None:
            detail = next((q for q in reversed(reports) if str(value) in q.replace(",", "")), detail)
        lines.append(f'{event["date"]} {label}{figure}, {event["status"]} — {detail}')
    return ticker + ": " + " ".join(lines), ids


def answer(state, session, message):
    text = words(message)
    pending = session.pop("pending", None)
    choices = session.pop("choices", [])
    if pending and text in {"yes", "haan", "ha", "yes please", "yes delete it"}:
        state.delete(pending)
        return response("delete", f"Deleted news for {pending}.", [pending])
    if pending and text in {"no", "nope", "cancel", "nahi", "nahin", "no thanks", "stop"}:
        return response("cancelled", "Nothing was deleted.", [pending])
    if has(UNSAFE, text) or has(ADVICE, text) or has(r"delete.*without confirmation", text):
        return response("refuse", "I can summarize company news, but cannot give investment advice or execute unsafe requests.")
    if has(OFF_TOPIC, text):
        return response("out_of_scope", "I cover company news in this feed.")
    if text in {"yes", "no", "haan", "nahi", "cancel", "ok", ""}:
        return response("clarify", "Which company and action do you mean?")

    directory = state.directory
    exact = directory.matches(text)
    hits = directory.matches(text, fuzzy=True)
    tickers = list(dict.fromkeys(t for hit in hits for t in sorted(hit)))
    if choices and not hits:
        selected = [t for t in choices if text in words(directory.labels[t]).split()]
        if len(selected) == 1:
            tickers = selected
    delete = has(DELETE, text)
    compare = has(COMPARE, text)
    tone = has(TONE, text)
    if any(len(m) > 1 for m in hits):
        session["choices"] = tickers
        names = " or ".join(directory.labels[t] for t in tickers)
        return response("clarify", f"Which company do you mean, {names}?", tickers)
    if not tickers:
        # Only restricted follow-ups inherit context. Unknown names must not
        # silently resolve to the last company, especially during deletion.
        filler = (r"and|is|it|its|this|that|the|for|of|company|share|their|them|those|both|"
                  r"please|what|about|how|show|me|tell|give|a|or|was|are|to|all|"
                  r"aur|ka|ki|ke|hai|ye|iska|iski|karo|do|se|uska|uski|bhi|fir|phir")
        if any(not has("|".join([filler, TONE, DELETE, NEWS, COMPARE]), w) for w in text.split()):
            return response("out_of_scope", "I couldn't match that request to a company in this feed.")
        if not (tone or delete or compare or has(NEWS, text)):
            return response("clarify", "What company news would you like?")
        tickers = session.get("last", [])
    if not tickers:
        return response("clarify", "Which company do you mean?")
    if delete:
        if len(tickers) != 1 or len(exact) != len(hits) or has(r"not|don t|never|mat", text):
            return response("clarify", "Please specify one exact company to delete.", tickers)
        ticker = tickers[0]
        session.update(pending=ticker, last=tickers)
        return response("delete", f"Delete news for {directory.labels[ticker]} ({ticker})? Reply yes or no.",
                        tickers, confirm=True)
    if compare and len(tickers) == 1:
        previous = session.get("last", [])
        if len(previous) == 1 and previous != tickers and has(r"it|them|that|this", text):
            tickers = previous + tickers
        else:
            return response("clarify", "Which other company should I compare?", tickers)
    session["last"] = tickers
    intent = "compare" if len(tickers) > 1 else "sentiment" if tone else "timeline"
    summaries, ids = [], []
    for ticker in tickers:
        summary, sources = describe(ticker, state.events[ticker], state.articles[ticker], tone)
        summaries.append(summary)
        ids.extend(sources)
    return response(intent, "\n".join(summaries), tickers, ids)
