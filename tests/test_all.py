import os
import shutil
import sqlite3
import sys
import tempfile
import xml.dom.minidom
import zipfile
from pathlib import Path

TMP = Path(tempfile.mkdtemp())
os.environ["KINDLE_MCP_DIR"] = str(TMP / "app")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from kindle_mcp.clippings import Highlight, clean_title, find_book, parse_clippings
from kindle_mcp.device import is_book, nice_name
from kindle_mcp.epub import make_epub, read_metadata, replace_metadata

HERE = Path(__file__).parent
SAMPLE = (HERE / "sample_clippings.txt").read_text(encoding="utf-8-sig")


def test_clippings():
    h = parse_clippings(SAMPLE)
    med = [x for x in h if x.book == "Meditations"]
    assert len(med) == 1, med
    assert med[0].text.endswith("find strength.")
    assert med[0].note == "remember this for the exam"
    assert med[0].author == "Marcus Aurelius" and med[0].page == "12" and med[0].start == 170
    gs = [x for x in h if x.book.startswith("Grande")]
    assert {x.kind for x in gs} == {"highlight", "note"}
    assert gs[0].author == "Guimarães Rosa" and gs[0].end == 503
    assert find_book(h, "sertao") == ["Grande Sertão: Veredas"]


def test_titles():
    cases = {
        "STONER _ a novel -- John Williams -- 1965 -- Vintage Classics -- 9781784875961 -- 82ec2d7f349349d98ac8b861b91df442 -- Anna's Archive": "STONER: a novel, John Williams",
        "Noturno do Chile -- Bolaño, Roberto -- 2000 -- Companhia das Letras -- 9788535905502 -- Anna'_CD9D4C7AD96E46F78C82975F82A8A5FD": "Noturno do Chile, Roberto Bolaño",
        "Infinite Jest_8B487EF956FA482BA9A04750010521E2": "Infinite Jest",
        "As Aventuras no Roblox - Primeiro Conjunto_B0C976PJ9D_sample": "As Aventuras no Roblox - Primeiro Conjunto (sample)",
    }
    for raw, want in cases.items():
        assert nice_name("Downloads/Items01/" + raw) == want, (nice_name(raw), want)
    assert not is_book(".cache/kf8/0141248db5337fd38f760c1d7904d933") and not is_book("dictionaries/Oxford")
    assert clean_title("Basic mathematics{Lang, Serge}(1971, Addison-Wesley)") == ("Basic mathematics", "Serge Lang")


def test_epub():
    file, chapters = make_epub("Test & co", "Intro\n\n# One\n\ntext *ok*\n\n# Two\n\n- a\n- b\n\n| x | y |\n|---|---|\n| 1 | 2 |", TMP / "t.epub")
    assert chapters == 3
    with zipfile.ZipFile(file) as z:
        assert z.namelist()[0] == "mimetype" and z.getinfo("mimetype").compress_type == zipfile.ZIP_STORED
        for n in z.namelist():
            if n.endswith((".xhtml", ".opf", ".xml")):
                xml.dom.minidom.parseString(z.read(n))


def test_metadata():
    file, _ = make_epub("STONER _ a novel -- John Williams -- Anna's Archive", "# A\n\nhi", TMP / "m1.epub", author="Someone")
    assert read_metadata(file)[1] == "Someone"
    replace_metadata(file, TMP / "m2.epub", "Stoner: a novel", "John Williams")
    assert read_metadata(TMP / "m2.epub") == ("Stoner: a novel", "John Williams")
    with zipfile.ZipFile(TMP / "m2.epub") as z:
        assert z.namelist()[0] == "mimetype" and "OEBPS/ch01.xhtml" in z.namelist()


def test_mail():
    import smtplib
    from kindle_mcp import mail
    sent = []

    class FakeSMTP:
        def __init__(self, *a, **k): pass
        def __enter__(self): return self
        def __exit__(self, *a): pass
        def login(self, user, password): assert user == "me@gmail.com" and password == "abcdabcdabcdabcd"
        def send_message(self, m): sent.append(m)

    smtplib.SMTP_SSL = FakeSMTP
    os.environ.update(GMAIL_USER="me@gmail.com", GMAIL_APP_PASSWORD="abcd abcd abcd abcd", KINDLE_EMAIL="me_123@kindle.com")
    file, _ = make_epub("Book", "# A\n\nhi", TMP / "b.epub")
    assert mail.send(file, "Book") == "me_123@kindle.com"
    attachment = next(sent[0].iter_attachments())
    assert attachment.get_filename() == "b.epub" and attachment.get_content_type() == "application/epub+zip"
    bad = TMP / "x.azw3"
    bad.write_text("x")
    try:
        mail.send(bad, "x")
        assert False
    except ValueError:
        pass


def test_vocabulary():
    from kindle_mcp.vocabulary import read_words, save_anki
    db = TMP / "vocab.db"
    con = sqlite3.connect(db)
    con.executescript("""
    CREATE TABLE WORDS (id TEXT PRIMARY KEY, word TEXT, stem TEXT, lang TEXT, category INTEGER, timestamp INTEGER, profileid TEXT);
    CREATE TABLE LOOKUPS (id TEXT PRIMARY KEY, word_key TEXT, book_key TEXT, dict_key TEXT, pos TEXT, usage TEXT, timestamp INTEGER);
    CREATE TABLE BOOK_INFO (id TEXT PRIMARY KEY, asin TEXT, guid TEXT, lang TEXT, title TEXT, authors TEXT);
    INSERT INTO BOOK_INFO VALUES ('b1','A1','g','en','Meditations','Marcus Aurelius');
    INSERT INTO WORDS VALUES ('en:fortitude','fortitude','fortitude','en',0,1,'');
    INSERT INTO WORDS VALUES ('en:transient','transient','transient','en',0,1,'');
    INSERT INTO LOOKUPS VALUES ('l1','en:fortitude','b1','d','1','Bear it with fortitude.',1700000000000);
    INSERT INTO LOOKUPS VALUES ('l2','en:transient','b1','d','2','All things are transient.',1700000100000);
    INSERT INTO LOOKUPS VALUES ('l3','en:fortitude','b1','d','3','Again fortitude.',1600000000000);
    """)
    con.commit()
    con.close()
    words = read_words(db, book="medita")
    assert [w["word"] for w in words] == ["transient", "fortitude"]
    assert words[1]["lookups"] == 2 and words[1]["sentence"] == "Bear it with fortitude."
    file = save_anki([{"front": "fortitude", "back": "courage\n<i>Bear it</i>"}], TMP / "anki.txt")
    lines = file.read_text(encoding="utf-8").splitlines()
    assert lines[0] == "#separator:tab" and lines[3] == "fortitude\tcourage<br><i>Bear it</i>"


def test_review():
    from kindle_mcp import review
    hs = [Highlight(f"Book {i % 3}", None, "highlight", f"A fairly long highlight number {i} to review") for i in range(12)]
    first = review.pick(hs, 6)
    assert len(first) == 6 and len({h.book for h in first}) == 3
    review.mark([review.key(h) for h in first])
    second = review.pick(hs, 6)
    assert not set(map(review.key, first)) & set(map(review.key, second))
    md = review.digest_markdown(second, {review.key(second[0]): "My comment."})
    assert md.startswith("# Highlights of the week") and "My comment." in md and md.count("\n## ") == 6


def test_articles():
    from kindle_mcp.articles import articles_markdown, extract
    body = "".join(f"<p>Paragraph {i} of the article, with enough text to count as real content, about chess and learning.</p>" for i in range(8))
    html = f"<html><head><title>How to learn chess</title><meta name='author' content='Ana'></head><body><nav>Menu Home About</nav><article><h1>How to learn chess</h1><h2>Start</h2>{body}</article><footer>Footer</footer></body></html>"
    a = extract(html, "https://example.com/chess")
    assert a["title"] == "How to learn chess" and "Paragraph 7" in a["text"] and "Menu Home" not in a["text"]
    assert not any(line.startswith("# ") for line in a["text"].splitlines())
    _, chapters = make_epub("A", articles_markdown([a, a]), TMP / "art.epub")
    assert chapters == 2


def test_export():
    from kindle_mcp.export import export
    h = parse_clippings(SAMPLE)
    folder = TMP / "export"
    export(h, folder, ["Meditations"])
    file = folder / "Meditations.md"
    text = file.read_text(encoding="utf-8")
    assert text.startswith('---\ntitle: "Meditations"') and "**Note:** remember this for the exam" in text
    file.write_text(text.replace("## Kindle highlights", "My thoughts on the book.\n\n## Kindle highlights") + "\nMy ending.\n", encoding="utf-8")
    export(h, folder, ["Meditations"])
    again = file.read_text(encoding="utf-8")
    assert "My thoughts on the book." in again and "My ending." in again and again.count("kindle:start") == 1


def test_new_books():
    import kindle_mcp.server as sv
    folder = TMP / "books"
    folder.mkdir()
    make_epub("Noturno do Chile -- Bolaño, Roberto -- 2000 -- Anna's Archive", "# A\n\nhi", folder / "Noturno do Chile -- Bolaño, Roberto -- Anna's Archive.epub")
    (folder / "notes.xyz").write_text("x")
    sent = []
    sv.send_or_explain = lambda file, subject: sent.append(file.name) or "me@kindle.com"
    os.environ["KINDLE_BOOKS_FOLDER"] = str(folder)
    assert "Noturno" in sv.send_new_books(list_only=True)
    result = sv.send_new_books()
    assert "Noturno do Chile, Roberto Bolaño" in result and sent == ["Noturno do Chile.epub"], (result, sent)
    assert "No new books" in sv.send_new_books()


def test_migration():
    import json
    import kindle_mcp.server as sv
    from kindle_mcp import review
    sv.APP_DIR.mkdir(parents=True, exist_ok=True)
    review.HISTORY.unlink(missing_ok=True)
    (sv.APP_DIR / "revisao.json").write_text(json.dumps({"abc": {"vezes": 2, "ultima": 5}}), encoding="utf-8")
    sv.migrate_old_files()
    assert json.loads(review.HISTORY.read_text(encoding="utf-8")) == {"abc": {"times": 2, "last": 5}}


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok", name)
    shutil.rmtree(TMP, ignore_errors=True)
