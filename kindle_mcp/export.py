import re
from pathlib import Path

START = "<!-- kindle:start (written by kindle-mcp; anything outside this block is yours and is never touched) -->"
END = "<!-- kindle:end -->"


def file_name(title):
    name = re.sub(r'[\\/:*?"<>|]+', "", title)
    name = re.sub(r"\s+", " ", name).strip(" .")
    return (name[:100] or "book") + ".md"


def block(highlights):
    lines = [START, ""]
    for h in highlights:
        lines.extend("> " + line for line in h.text.split("\n"))
        where = ", ".join(x for x in (f"p. {h.page}" if h.page else "", f"loc. {h.start}" if h.start else "") if x)
        if where:
            lines.append(f"> — {where}")
        lines.append("")
        if h.note:
            lines += [f"**Note:** {h.note}", ""]
    lines.append(END)
    return "\n".join(lines)


def export(highlights, folder, books):
    folder = Path(folder).expanduser()
    folder.mkdir(parents=True, exist_ok=True)
    done = []
    for book in books:
        of_book = sorted((h for h in highlights if h.book == book), key=lambda h: (h.start is None, h.start or 0))
        if not of_book:
            continue
        file = folder / file_name(book)
        new = block(of_book)
        if file.exists():
            current = file.read_text(encoding="utf-8")
            if START in current and END in current:
                before, rest = current.split(START, 1)
                text = before + new + rest.split(END, 1)[1]
            else:
                text = current.rstrip() + "\n\n## Kindle highlights\n\n" + new + "\n"
        else:
            author = of_book[0].author
            top = ["---", f'title: "{book.replace(chr(34), chr(39))}"']
            if author:
                top.append(f'author: "{author.replace(chr(34), chr(39))}"')
            top += ["tags: [books, kindle]", "---", "", f"# {book}", ""]
            if author:
                top += [f"*{author}*", ""]
            top += ["## Kindle highlights", ""]
            text = "\n".join(top) + new + "\n"
        file.write_text(text, encoding="utf-8")
        done.append({"book": book, "file": str(file), "highlights": len(of_book)})
    return done
