import re
import uuid
import zipfile
from datetime import datetime, timezone
from html import escape
from pathlib import Path

import markdown

CSS = """body { font-family: serif; line-height: 1.5; margin: 0 5%; }
h1, h2, h3 { line-height: 1.2; }
blockquote { margin: 1em 1.5em; font-style: italic; }
pre, code { font-family: monospace; white-space: pre-wrap; }
table { border-collapse: collapse; } td, th { border: 1px solid #999; padding: 0.2em 0.5em; }"""


def chapters(text, title):
    # every "# " starts a chapter; whatever comes before the first one goes in a chapter named after the document
    parts, current, name = [], [], title
    for line in text.replace("\r\n", "\n").split("\n"):
        m = re.match(r"^#\s+(.+)$", line)
        if m:
            if "".join(current).strip():
                parts.append((name, "\n".join(current)))
            name, current = m.group(1).strip(), [line]
        else:
            current.append(line)
    if "".join(current).strip() or not parts:
        parts.append((name, "\n".join(current)))
    return parts


def xhtml(title, body, lang):
    return f"""<?xml version="1.0" encoding="utf-8"?>
<!DOCTYPE html>
<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" lang="{lang}" xml:lang="{lang}">
<head><meta charset="utf-8"/><title>{escape(title)}</title><link rel="stylesheet" type="text/css" href="style.css"/></head>
<body>
{body}
</body>
</html>"""


def make_epub(title, markdown_text, dest, author="Claude", lang="en"):
    md = markdown.Markdown(extensions=["extra", "sane_lists"], output_format="xhtml")
    parts = chapters(markdown_text, title)
    files = []
    for i, (name, text) in enumerate(parts, 1):
        body = md.reset().convert(text)
        if not body.lstrip().startswith("<h1"):
            body = f"<h1>{escape(name)}</h1>\n{body}"
        files.append((f"ch{i:02d}.xhtml", name, xhtml(name, body, lang)))

    uid = f"urn:uuid:{uuid.uuid4()}"
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    manifest = "\n".join(f'    <item id="c{i}" href="{a}" media-type="application/xhtml+xml"/>' for i, (a, _, _) in enumerate(files, 1))
    spine = "\n".join(f'    <itemref idref="c{i}"/>' for i in range(1, len(files) + 1))
    opf = f"""<?xml version="1.0" encoding="utf-8"?>
<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="id" xml:lang="{lang}">
  <metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
    <dc:identifier id="id">{uid}</dc:identifier>
    <dc:title>{escape(title)}</dc:title>
    <dc:creator>{escape(author)}</dc:creator>
    <dc:language>{lang}</dc:language>
    <meta property="dcterms:modified">{now}</meta>
  </metadata>
  <manifest>
    <item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>
    <item id="css" href="style.css" media-type="text/css"/>
{manifest}
  </manifest>
  <spine>
{spine}
  </spine>
</package>"""
    items = "\n".join(f'      <li><a href="{a}">{escape(n)}</a></li>' for a, n, _ in files)
    nav = xhtml("Contents", f'<nav epub:type="toc" id="toc"><h1>Contents</h1>\n    <ol>\n{items}\n    </ol>\n</nav>', lang)
    container = """<?xml version="1.0" encoding="utf-8"?>
<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">
  <rootfiles><rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/></rootfiles>
</container>"""

    dest = Path(dest)
    with zipfile.ZipFile(dest, "w") as z:
        z.writestr(zipfile.ZipInfo("mimetype"), "application/epub+zip", compress_type=zipfile.ZIP_STORED)
        z.writestr("META-INF/container.xml", container, compress_type=zipfile.ZIP_DEFLATED)
        z.writestr("OEBPS/content.opf", opf, compress_type=zipfile.ZIP_DEFLATED)
        z.writestr("OEBPS/nav.xhtml", nav, compress_type=zipfile.ZIP_DEFLATED)
        z.writestr("OEBPS/style.css", CSS, compress_type=zipfile.ZIP_DEFLATED)
        for a, _, content in files:
            z.writestr(f"OEBPS/{a}", content, compress_type=zipfile.ZIP_DEFLATED)
    return dest, len(files)


def read_metadata(file):
    """Title and author stored inside an EPUB (or None, None)."""
    try:
        with zipfile.ZipFile(file) as z:
            container = z.read("META-INF/container.xml").decode("utf-8", "replace")
            opf = re.search(r'full-path="([^"]+)"', container).group(1)
            text = z.read(opf).decode("utf-8", "replace")
    except (KeyError, AttributeError, zipfile.BadZipFile, OSError):
        return None, None
    title = re.search(r"<dc:title[^>]*>(.*?)</dc:title>", text, re.S)
    author = re.search(r"<dc:creator[^>]*>(.*?)</dc:creator>", text, re.S)
    strip = lambda m: re.sub(r"<[^>]+>", "", m.group(1)).strip() if m else None
    return strip(title), strip(author)


def replace_metadata(source, dest, title, author=None):
    """Copies the EPUB with a new title and author in content.opf. The rest of the book stays the same."""
    with zipfile.ZipFile(source) as z:
        container = z.read("META-INF/container.xml").decode("utf-8", "replace")
        opf = re.search(r'full-path="([^"]+)"', container).group(1)
        with zipfile.ZipFile(dest, "w") as new:
            new.writestr(zipfile.ZipInfo("mimetype"), "application/epub+zip", compress_type=zipfile.ZIP_STORED)
            for item in z.infolist():
                if item.filename == "mimetype":
                    continue
                data = z.read(item.filename)
                if item.filename == opf:
                    t = data.decode("utf-8", "replace")
                    if re.search(r"<dc:title[^>]*>.*?</dc:title>", t, re.S):
                        t = re.sub(r"(<dc:title[^>]*>).*?(</dc:title>)", lambda m: m.group(1) + escape(title) + m.group(2), t, count=1, flags=re.S)
                    else:
                        t = re.sub(r"(<metadata[^>]*>)", lambda m: m.group(1) + f"<dc:title>{escape(title)}</dc:title>", t, count=1)
                    if author:
                        if re.search(r"<dc:creator[^>]*>.*?</dc:creator>", t, re.S):
                            t = re.sub(r"(<dc:creator[^>]*>).*?(</dc:creator>)", lambda m: m.group(1) + escape(author) + m.group(2), t, count=1, flags=re.S)
                        else:
                            t = re.sub(r"(<metadata[^>]*>)", lambda m: m.group(1) + f"<dc:creator>{escape(author)}</dc:creator>", t, count=1)
                    data = t.encode("utf-8")
                new.writestr(item, data, compress_type=zipfile.ZIP_DEFLATED)
    return dest
