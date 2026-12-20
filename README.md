# kindle-mcp

An MCP server that lets Claude (or any MCP client) work with your Kindle:

- **Highlights and notes**: read, search and list them from `My Clippings.txt`, with extended highlights merged and notes attached to the passage they belong to.
- **Vocabulary**: the words you looked up in the dictionary (Vocabulary Builder), with the sentence they came from. Claude can also turn them into Anki flashcards.
- **Books on the device**: what is stored on the Kindle, with readable titles instead of file names.
- **Send to Kindle**: turns Markdown into an EPUB and emails it to your Kindle. It can also send a file from your computer, web articles without the menus and ads, or every new book in a folder.
- **Clean titles**: books downloaded from the web often arrive as `STONER _ a novel -- John Williams -- 1965 -- ... -- Anna's Archive`. Before sending, the title and author are cleaned up (inside the EPUB, or in the file name for other formats), so the Kindle shows `STONER: a novel` by John Williams.
- **Highlights digest**: a short EPUB with passages to reread, picked with spaced repetition (7, 14, 28... days), which Claude can annotate.
- **Markdown export**: one file per book, ready for Obsidian, Quartz or a blog. If you run it again, it only updates the highlights block, so your own writing in the file stays.

It works with Kindles that mount as a USB drive and with the newer ones (2024+, Scribe) that only show up as an MTP device on Windows. Every read keeps a copy in `~/.kindle-mcp`, so highlights stay available with the Kindle unplugged. My Clippings.txt is understood in English, Portuguese and Spanish.

## Tools

| Tool | What it does |
|---|---|
| `kindle_status` | Where highlights come from and whether sending is set up |
| `list_books_with_highlights` | Books with highlights, most first |
| `book_highlights` | All highlights and notes of a book, in order |
| `search_highlights` | Searches words in highlights and notes (accent and case insensitive) |
| `recent_highlights` | The latest highlights |
| `books_on_kindle` | Books and documents stored on the device |
| `looked_up_words` | Vocabulary Builder words, filterable by book, language and date |
| `save_anki_cards` | Writes flashcards to a file Anki imports |
| `pick_highlights_to_review` | Picks passages to reread (spaced repetition) |
| `send_highlights_digest` | Sends the digest to the Kindle and marks the passages as reviewed |
| `send_articles_to_kindle` | Sends up to 10 web articles as one EPUB |
| `export_highlights_markdown` | Exports highlights to Markdown |
| `send_text_to_kindle` | Markdown to EPUB to Kindle |
| `send_file_to_kindle` | Sends a file from the computer, with a clean title |
| `send_new_books` | Sends the books in the books folder that weren't sent yet |

## Setup

### 1. Send to Kindle by email

1. Find your Kindle address (`something@kindle.com`) at Amazon > *Content & Devices* > *Preferences* > *Personal Document Settings*.
2. On the same page, add your Gmail address to the *Approved Personal Document E-mail List*.
3. Turn on 2-step verification in your Google account and create an **app password** at <https://myaccount.google.com/apppasswords>. It has 16 letters. Use it instead of your normal password.

Other SMTP servers work too: set `SMTP_HOST` and `SMTP_PORT`.

### 2. Install

Python 3.10 or newer.

```bash
git clone https://github.com/lfernascimento/kindle-mcp
cd kindle-mcp
python -m venv .venv
.venv\Scripts\activate          # Windows (on macOS/Linux: source .venv/bin/activate)
pip install -e .
```

### 3. Connect it to Claude

**Option A: Claude Desktop extension (Windows).** Build the bundle and install it from *Settings > Extensions*. Its settings hold your Gmail, app password (stored in the Windows Credential Manager), Kindle email and books folder.

```bash
pip install --target lib "mcp>=2.3,<3" "markdown>=3.5" "trafilatura>=2.0"
npx @anthropic-ai/mcpb pack . kindle.mcpb
```

The extension runs `python` from your PATH and loads the libraries from `lib/`. Build it on the same operating system you'll use it on, since some libraries are compiled.

**Option B: any MCP client.** Copy `.env.example` to `.env`, fill it in, and add the server to the client's config. For Claude Desktop, in `claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "kindle": {
      "command": "C:\\path\\to\\kindle-mcp\\.venv\\Scripts\\python.exe",
      "args": ["-m", "kindle_mcp"]
    }
  }
}
```

For Claude Code: `claude mcp add kindle -- /path/to/kindle-mcp/.venv/bin/python -m kindle_mcp`.

### Settings

| Variable | Use |
|---|---|
| `GMAIL_USER`, `GMAIL_APP_PASSWORD`, `KINDLE_EMAIL` | Sending to the Kindle |
| `KINDLE_BOOKS_FOLDER` | Folder used by `send_new_books` |
| `KINDLE_CLIPPINGS`, `KINDLE_VOCAB` | Point to copies of `My Clippings.txt` / `vocab.db` if the Kindle isn't found |
| `KINDLE_ROOT` | The Kindle's mount point, if it's somewhere unusual |
| `KINDLE_MCP_DIR` | Where copies and history are kept (default `~/.kindle-mcp`) |
| `SMTP_HOST`, `SMTP_PORT` | Another email server (default Gmail, 465) |

## Weekly digest without opening Claude

`kindle-digest` sends the digest from the command line. To run it every Sunday at 9am with the Windows Task Scheduler:

```bat
schtasks /create /tn "Kindle digest" /sc weekly /d SUN /st 09:00 /tr "C:\path\to\kindle-mcp\.venv\Scripts\kindle-digest.exe"
```

On macOS or Linux, use cron: `0 9 * * 0 /path/to/kindle-mcp/.venv/bin/kindle-digest`.

## Notes

- **Vocabulary**: some newer Kindles don't expose `system/vocabulary` over USB. Then `looked_up_words` can't read it.
- **Books on the device**: store-bought books have codes as file names; the titles shown are a cleanup of those names, and books you sent by email are named after their title.
- **What reaches Claude**: highlights, words and articles go to the model as data. The server tells the client to treat them that way and to confirm before sending anything.
- **Limits**: Send to Kindle accepts files up to 50 MB by email. Formats: EPUB, PDF, DOCX, DOC, TXT, RTF, HTML and images.

## Tests

```bash
python tests/test_all.py
```

## License

MIT
