import re
from urllib.parse import urlparse

import trafilatura


def download(url):
    html = trafilatura.fetch_url(url)
    if not html:
        raise ValueError(f"Couldn't open {url}. The site may be down or block automated access.")
    return extract(html, url)


def extract(html, url=""):
    text = trafilatura.extract(html, url=url or None, output_format="markdown", include_comments=False,
                               include_tables=True, include_links=False, include_images=False, favor_precision=True)
    if not text or len(text) < 200:
        raise ValueError(f"Couldn't find the article text at {url or 'that page'}. It may need a login, be paywalled, or be video only.")
    meta = trafilatura.extract_metadata(html, default_url=url or None)
    title = (meta.title if meta and meta.title else None) or urlparse(url).netloc or "Article"
    author = meta.author if meta and meta.author else None
    site = (meta.sitename if meta and meta.sitename else None) or urlparse(url).netloc
    # headings inside the article go down one level, because "# " is what splits EPUB chapters
    text = re.sub(r"^(#{1,5})\s", lambda m: "#" + m.group(1) + " ", text, flags=re.M)
    return {"title": title.strip(), "author": author, "site": site, "url": url, "text": text}


def articles_markdown(articles):
    parts = []
    for a in articles:
        byline = " · ".join(x for x in (a["site"], a["author"]) if x)
        parts += [f"# {a['title']}", "", f"*{byline}*" if byline else "", "", a["text"], "", f"Original: {a['url']}" if a["url"] else "", ""]
    return "\n".join(parts)
