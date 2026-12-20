import csv
import sqlite3
import time
from pathlib import Path

from .clippings import fold


def read_words(path, limit=50, book=None, lang=None, days=None):
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        rows = con.execute("""
            SELECT w.word, w.stem, w.lang, l.usage, b.title, b.authors, l.timestamp
            FROM LOOKUPS l
            JOIN WORDS w ON w.id = l.word_key
            LEFT JOIN BOOK_INFO b ON b.id = l.book_key
            ORDER BY l.timestamp DESC
        """).fetchall()
    finally:
        con.close()

    cutoff = (time.time() - days * 86400) * 1000 if days else None
    target = fold(book) if book else None
    words = {}
    for word, stem, word_lang, sentence, title, authors, when in rows:
        if cutoff and (when or 0) < cutoff:
            continue
        if lang and (word_lang or "").lower() != lang.lower():
            continue
        if target and target not in fold(title or ""):
            continue
        key = (stem or word).lower()
        if key in words:
            words[key]["lookups"] += 1
            continue
        words[key] = {
            "word": word, "stem": stem, "lang": word_lang, "sentence": (sentence or "").strip(),
            "book": title, "author": authors, "date": time.strftime("%Y-%m-%d", time.localtime((when or 0) / 1000)), "lookups": 1,
        }
    return list(words.values())[:limit]


def save_anki(cards, file):
    """Writes a .txt file that Anki imports directly (File > Import)."""
    file = Path(file).expanduser()
    file.parent.mkdir(parents=True, exist_ok=True)
    with open(file, "w", encoding="utf-8", newline="") as f:
        f.write("#separator:tab\n#html:true\n#columns:Front\tBack\n")
        writer = csv.writer(f, delimiter="\t", quoting=csv.QUOTE_MINIMAL, lineterminator="\n")
        for c in cards:
            writer.writerow([c["front"].replace("\n", "<br>"), c["back"].replace("\n", "<br>")])
    return file
