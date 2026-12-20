import hashlib
import json
import random
import time
from collections import defaultdict

from .device import APP_DIR

HISTORY = APP_DIR / "review.json"
DAY = 86400


def key(h):
    return hashlib.sha1((h.book + "|" + h.text[:300]).encode("utf-8")).hexdigest()[:12]


def read_history():
    try:
        return json.loads(HISTORY.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def mark(keys):
    history = read_history()
    now = time.time()
    for k in keys:
        item = history.get(k, {"times": 0})
        history[k] = {"times": item["times"] + 1, "last": now}
    APP_DIR.mkdir(parents=True, exist_ok=True)
    HISTORY.write_text(json.dumps(history), encoding="utf-8")


def pick(highlights, amount=10):
    """Spaced repetition: a highlight comes back after 7, 14, 28... days. Never-seen ones go first,
    and the picks rotate between books so a digest isn't all from one."""
    history = read_history()
    now = time.time()
    new, due = [], []
    for h in highlights:
        if len(h.text) < 15:
            continue
        item = history.get(key(h))
        if not item:
            new.append(h)
        elif now - item["last"] >= 7 * DAY * 2 ** (item["times"] - 1):
            due.append((now - item["last"], h))
    random.shuffle(new)
    due = [h for _, h in sorted(due, key=lambda x: -x[0])]
    candidates = due[: amount // 2] + new
    candidates += [h for h in due if h not in candidates]

    by_book = defaultdict(list)
    for h in candidates:
        by_book[h.book].append(h)
    picked = []
    while len(picked) < amount and any(by_book.values()):
        for book in list(by_book):
            if by_book[book] and len(picked) < amount:
                picked.append(by_book[book].pop(0))
    return picked


def digest_markdown(picked, comments=None, title="Highlights of the week"):
    comments = comments or {}
    parts = [f"# {title}", "", f"*{time.strftime('%Y-%m-%d')}: {len(picked)} passages to reread.*", ""]
    for h in picked:
        parts.append(f"## {h.book}" + (f", {h.author}" if h.author else ""))
        parts.append("")
        parts.extend("> " + line for line in h.text.split("\n"))
        parts.append("")
        if h.note:
            parts += [f"**Your note:** {h.note}", ""]
        if comments.get(key(h)):
            parts += [comments[key(h)], ""]
    return "\n".join(parts)
