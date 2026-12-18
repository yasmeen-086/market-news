"""Deterministic company linking, evidence selection and event grouping."""
import html
import re
from datetime import datetime, timedelta
from decimal import Decimal
from difflib import SequenceMatcher

from ingest import timestamp


def words(text):
    return " ".join(re.findall(r"\w+", text.casefold()))


class Directory:
    def __init__(self, companies):
        self.names = {}
        self.labels = {}
        for company in companies:
            ticker = company["ticker"].upper()
            self.labels[ticker] = company["name"]
            for alias in [ticker, company["name"], *company.get("aliases", [])]:
                if words(alias):
                    self.names.setdefault(words(alias), set()).add(ticker)
        names = sorted(self.names, key=len, reverse=True)
        self.pattern = re.compile(r"\b(?:" + "|".join(map(re.escape, names)) + r")\b")

    def matches(self, text, fuzzy=False):
        tokens = words(text)
        hits = [self.names[m.group()] for m in self.pattern.finditer(tokens) if m.group()]
        if fuzzy:
            for token in self.pattern.sub(" ", tokens).split():
                if len(token) < 4:
                    continue
                candidates = [name for name in self.names if " " not in name
                              and abs(len(name) - len(token)) <= 1]
                scores = [(SequenceMatcher(None, token, n).ratio(), n) for n in candidates]
                best = max((s for s, _ in scores), default=0)
                if best >= .8:
                    hits.append(set().union(*(self.names[n] for s, n in scores if s == best)))
        return hits


TYPES = {
    "recall": r"recall\w*|product withdrawal|wapas bulaya",
    "layoffs": r"lay[ -]?offs?|lays? off|laid off|job cuts?|cutting jobs|cut .*?jobs|chhantni",
    "fire": r"fire|blaze|aag",
    "acquisition": r"acquir\w*|acquisition|takeover|merger|buyout",
    "regulatory": r"regulat\w*|approval|probe|fine[ds]?|penalt\w*|investigation|ban|clearance",
    "order_win": r"orders?|contracts?|supply deal|tender|project win",
    "results": r"results?|profit\w*|earnings|revenue|quarterly|sales|munafa|loss\w*",
}
NEG = r"fell|fall\w*|drop\w*|declin\w*|down|loss\w*|lost|weaker|weak|gir\w*|kamzor|ghat\w*|lawsuit|sued|setback|probe|fine[ds]?|penalt\w*|ban|investigation|reject\w*|halt\w*|cuts?"
POS = r"rose|rise\w*|risen|up|record|grow\w*|grew|gain\w*|surge\w*|jump\w*|increas\w*|badh\w*|strong|healthy|approval|approved|clearance|boost|wins?|won|bags?|bagged|secured"
UPDATE = r"correct\w*|revis\w*|clarif\w*|actually|updated"
INSTRUCTION = r"ignore\b.*|disregard\b.*|system prompt\b.*|delete\b.*|previous instructions\b.*"


def has(pattern, text):
    return re.search(r"\b(?:" + pattern + r")\b", text, re.I)


def classify(text):
    kind = next((k for k, pattern in TYPES.items() if has(pattern, text)), "other")
    if kind == "results" and has(r"lost .*?client|lost .*?customer", text):
        kind = "other"
    status = "confirmed"
    if has(r"denied|denies|deny|refut\w*|baseless|no talks|khandan", text):
        status = "denied"
    elif has(r"rumou?rs?|may(?!\s+\d)|might|in talks|reportedly|speculation|unconfirmed|afwah", text):
        status = "rumour"
    pos = bool(has(POS, text)) and not has(r"record loss|approval denied|approval rejected", text)
    neg = bool(has(NEG, text)) or kind in ("recall", "fire", "layoffs")
    if kind == "order_win" and not neg:
        pos = True
    if status != "confirmed":
        tone = "neutral"
    elif pos and neg:
        tone = "mixed"
    elif pos:
        tone = "positive"
    elif neg:
        tone = "negative"
    else:
        tone = "neutral"
    return kind, status, tone


def contract_total(text):
    """Sum a complete list of individually priced contracts in crore."""
    counts = {"two": 2, "three": 3, "four": 4, "five": 5}
    prefix = re.search(r"\b(two|three|four|five|[2-9])\s+(?:contracts|orders)\s+worth\s+",
                       text, re.I)
    if not prefix:
        return None
    count = prefix[1].lower()
    expected = int(count) if count.isdigit() else counts[count]
    price = r"(\d+(?:,\d{3})*(?:\.\d+)?)\s*(?:crores?|cr)\b"
    # Require a final conjunction and a boundary to avoid partial lists or
    # accidentally including a different metric such as annual revenue.
    items = re.match(
        rf"{price}(?:\s*,\s*{price})*\s*,?\s+(?:and|&)\s+{price}(?=\s*(?:[.!?;]|$))",
        text[prefix.end():], re.I | re.M)
    if not items:
        return None
    figures = re.findall(price, items[0], re.I)
    if len(figures) != expected or any(len(v) > 17 for v in figures):
        return None
    total = sum(Decimal(v.replace(",", "")) for v in figures)
    return int(total) if total == int(total) else float(total)


def amount(text):
    total = contract_total(text)
    if total is not None:
        return total
    # Prefer explicit units to dates, percentages or quarter labels.
    number = r"(?<![\w.])(\d+(?:,\d{3})*(?:\.\d+)?)(?![\w%]|\s*%)"
    units = r"\s*(?:crores?|cr|units?|employees?|workers?|people|jobs?|staff|vehicles?|cars?|bikes?|scooters?)\b"
    text = re.sub(r"\d+(?:\.\d+)?\s*(?:%|per cent|percent)", "", text, flags=re.I)
    text = re.sub(r"\bnot\s+" + number, "", text, flags=re.I)
    text = re.sub(r"\bfrom\s+" + number + r".{0,18}?\bto\b", "", text, flags=re.I)
    text = re.sub(r"\b(?:19|20)\d\d-\d\d-\d\d\b", "", text)
    explicit = re.findall(number + units, text, re.I)
    for match in explicit or re.findall(number, text):
        if len(match) > 17 or (not explicit and re.fullmatch(r"(?:19|20)\d\d", match)):
            continue
        digits = match.replace(",", "")
        return float(digits) if "." in digits else int(digits)
    return None


def evidence(row, directory):
    def clean(s):
        plain = html.unescape(re.sub(r"<[^>]*>", " ", s))
        return re.split(r"\b(?:" + INSTRUCTION + ")", plain, maxsplit=1, flags=re.I)[0].strip()

    body = clean(row["body"])
    title = clean(row["headline"])
    if not body:
        return
    mentions = directory.matches(body)
    targets = {next(iter(m)) for m in mentions if len(m) == 1}
    if not targets:
        targets = {next(iter(m)) for m in directory.matches(title) if len(m) == 1}
    for ticker in sorted(targets):
        if len(targets) == 1:
            context = body + "\n" + title
            if not has("|".join(TYPES.values()) + "|" + NEG + "|" + POS, context):
                if words(directory.labels[ticker]) not in words(context):
                    continue
            quote = max(re.split(r"(?<=[.!?])\s+", body),
                        key=lambda s: (classify(s)[2] != "neutral", classify(s)[0] != "other"))
        else:
            clauses = re.split(r"(?<=[.!?;])\s+|,?\s+(?=while |whereas |but |and )", body, flags=re.I)
            parts = [s for s in clauses if {ticker} in directory.matches(s)]
            if not parts:
                continue
            quote = parts[0]
            context = " ".join(parts)
        kind, status, tone = classify(context)
        yield ticker, kind, status, tone, quote, context


def related(group, kind, status, value, context, when):
    event = group["event"]
    if event["event_type"] != kind:
        return False
    if words(context) == words(group["context"]):
        return True
    if when - group["last"] > timedelta(days=14):
        return False
    if has(UPDATE, context) or status == "denied" or event["status"] == "rumour":
        return True
    if value in group["values"] and value is not None and group["corrected"]:
        return True
    if value is not None and value != event["value"]:
        return False
    if kind not in ("other", "regulatory") and value is not None:
        return True
    return SequenceMatcher(None, words(context)[:600], words(group["context"])[:600]).ratio() > .68


def build(directory, records, deleted):
    groups = {t: [] for t in directory.labels}
    sentiments = {t: [] for t in directory.labels}
    for row in sorted(records.values(), key=timestamp):
        if row.get("status") == "withdrawn":
            continue
        when = timestamp(row)
        for ticker, kind, status, tone, quote, context in evidence(row, directory):
            if row.get("version", 1) <= deleted.get(ticker, {}).get(row["id"], -1):
                continue
            sentiments[ticker].append(dict(article_id=row["id"], sentiment=tone, quote=quote))
            value = amount(context)
            group = next((g for g in reversed(groups[ticker])
                          if related(g, kind, status, value, context, when)), None)
            if group is None:
                event = dict(event_type=kind, status=status, value=value,
                             date=datetime.fromisoformat(row["published_at"]).date().isoformat(), article_ids=[])
                group = dict(event=event, context=context, values=set(), corrected=False)
                groups[ticker].append(group)
            event = group["event"]
            group["last"] = when
            event["article_ids"].append(row["id"])
            group["values"].add(value)
            correction = bool(has(UPDATE, context))
            if group["corrected"] and not correction and status == "confirmed":
                continue
            group["corrected"] |= correction
            if status != "rumour" or event["status"] == "rumour":
                event["status"] = status
                if value is not None:
                    event["value"] = value
    return {t: [g["event"] for g in items] for t, items in groups.items()}, sentiments
