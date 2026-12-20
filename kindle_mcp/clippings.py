import re
import unicodedata
from dataclasses import dataclass

SEPARATOR = "=========="


@dataclass
class Highlight:
    book: str
    author: str | None
    kind: str
    text: str
    page: str | None = None
    start: int | None = None
    end: int | None = None
    date: str | None = None
    note: str | None = None

    def as_dict(self):
        d = {"book": self.book, "author": self.author, "text": self.text}
        if self.page:
            d["page"] = self.page
        if self.start is not None:
            d["location"] = f"{self.start}-{self.end}" if self.end and self.end != self.start else str(self.start)
        if self.date:
            d["date"] = self.date
        if self.note:
            d["note"] = self.note
        return d


def split_title(line):
    line = line.replace("\ufeff", "").strip()
    m = re.match(r"^(.*)\s\(([^()]*)\)$", line)
    if m:
        return m.group(1).strip(), m.group(2).strip() or None
    return line, None


SITES = re.compile(r"(libgen(\.\w+)?|z-?lib(rary)?(\.\w+)?|anna[’']?s archive|b-ok\.\w+|epub\w*\.\w+)", re.I)


def person_name(s):
    s = s.strip(" ,;")
    if "," in s and s.count(",") == 1:
        last, first = [x.strip() for x in s.split(",")]
        if first and last and len(first.split()) <= 3 and len(last.split()) <= 3:
            return f"{first} {last}"
    return s


def looks_like_name(s):
    s = s.strip()
    return bool(s) and len(s.split()) <= 5 and not re.search(r"\d", s) and not SITES.search(s)


def clean_title(title, author=None):
    """Strips what comes from download file names: site names, year, publisher, ISBN, hashes."""
    t = re.sub(r"_[0-9A-F]{32}$", "", title.strip())
    t = re.sub(r"\s?_\s", ": ", t).replace("_", " ").replace("&#39;", "'").replace("&amp;", "&").strip()
    found = None

    m = re.match(r"^([^{}]+)\{([^{}]+)\}", t)
    if m:
        t, found = m.group(1), m.group(2)
    elif " -- " in t:
        parts = [x.strip() for x in t.split(" -- ")]
        t = parts[0]
        if len(parts) > 1:
            first = re.split(r"\s*[;\[]\s*|\s+&\s+|\s+(?:e|and)\s+", parts[1])[0]
            if looks_like_name(first):
                found = first
    elif " - " in t:
        parts = [x.strip() for x in t.split(" - ") if x.strip() and not SITES.fullmatch(x.strip())]
        if len(parts) >= 2 and looks_like_name(parts[0]) and "," in parts[0]:
            found, t = parts[0], " - ".join(parts[1:])
        else:
            t = " - ".join(parts)

    t = SITES.sub("", t)
    t = re.sub(r"\((?:[^()]*\d{4}[^()]*)\)", "", t)
    t = re.sub(r"\{[^{}]*\}", "", t)
    t = re.sub(r"\b(isbn(1[03])?[:\s]*[\dXx-]{10,17}|[0-9a-f]{32})\b", "", t, flags=re.I)
    t = re.sub(r"\s{2,}", " ", t).strip(" -–—,.;:")
    t = re.sub(r"\s+:", ":", t)
    if t.isupper() and len(t) > 4:
        t = t.title()

    if found:
        author = person_name(found)
    elif author:
        author = person_name(author)
    return t or title, author


# Kindle writes My Clippings.txt in the device language; English, Portuguese and Spanish are understood
def line_kind(meta):
    low = meta.lower()
    if "highlight" in low or "destaque" in low or "subrayado" in low:
        return "highlight"
    if "note" in low or "nota" in low:
        return "note"
    if "bookmark" in low or "marcador" in low:
        return "bookmark"
    return "other"


def read_meta(meta):
    page = re.search(r"(?:page|página|pagina)\s+([\w-]+)", meta, re.I)
    loc = re.search(r"(?:location|loc\.|posição|posicao|posición)\s+(\d+)(?:-(\d+))?", meta, re.I)
    date = re.search(r"(?:added on|adicionado:?|adicionado em|añadido el)\s*(.+)$", meta, re.I)
    start = int(loc.group(1)) if loc else None
    end = int(loc.group(2)) if loc and loc.group(2) else start
    if start is not None and end is not None and end < start:
        end = int(str(start)[: len(str(start)) - len(str(end))] + str(end))
    return (page.group(1) if page else None, start, end, date.group(1).strip() if date else None)


def parse_clippings(content):
    entries = []
    for block in content.replace("\r\n", "\n").split(SEPARATOR):
        lines = block.strip("\n").split("\n")
        while lines and not lines[0].strip():
            lines.pop(0)
        if len(lines) < 2:
            continue
        book, author = clean_title(*split_title(lines[0]))
        meta = lines[1].strip().lstrip("-").strip()
        text = "\n".join(lines[2:]).strip()
        kind = line_kind(meta)
        if kind == "bookmark" or not text:
            continue
        page, start, end, date = read_meta(meta)
        entries.append(Highlight(book, author, kind, text, page, start, end, date))
    return merge(entries)


def merge(entries):
    # Kindle keeps the old versions when you stretch a highlight; only the longest stays
    highlights = []
    for e in entries:
        if e.kind != "highlight":
            continue
        same = next((h for h in highlights if h.book == e.book and (e.text in h.text or h.text in e.text) and overlaps(h, e)), None)
        if same:
            if len(e.text) > len(same.text):
                highlights[highlights.index(same)] = e
            continue
        highlights.append(e)
    for n in (e for e in entries if e.kind == "note"):
        owner = next((h for h in highlights if h.book == n.book and h.end is not None and n.start is not None and h.start <= n.start <= h.end), None)
        if owner:
            owner.note = n.text if not owner.note else owner.note + "\n" + n.text
        else:
            highlights.append(n)
    return highlights


def overlaps(a, b):
    if a.start is None or b.start is None:
        return True
    return a.start <= (b.end or b.start) and b.start <= (a.end or a.start)


def fold(s):
    return "".join(c for c in unicodedata.normalize("NFD", s.lower()) if unicodedata.category(c) != "Mn")


def find_book(highlights, name):
    target = fold(name)
    books = sorted({h.book for h in highlights})
    exact = [b for b in books if fold(b) == target]
    if exact:
        return exact
    return [b for b in books if target in fold(b)]
