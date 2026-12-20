import os
import re
import shutil
import string
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from .clippings import clean_title

APP_DIR = Path(os.environ.get("KINDLE_MCP_DIR", Path.home() / ".kindle-mcp"))
BOOK_EXTENSIONS = {".azw", ".azw3", ".azw4", ".kfx", ".mobi", ".pdf", ".epub", ".txt", ".docx", ".prc"}

# The two files worth reading on the Kindle: (folders to it, file name, variable that points to a manual copy)
CLIPPINGS = (["documents"], "My Clippings.txt", "KINDLE_CLIPPINGS")
VOCABULARY = (["system", "vocabulary"], "vocab.db", "KINDLE_VOCAB")

# Kindles from 2024 on (and the Scribe) show up on Windows as MTP devices, with no drive letter.
# PowerShell reaches them through Explorer's "This PC" folder.
PS_KINDLE = r"""
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$shell = New-Object -ComObject Shell.Application
$kindle = $shell.Namespace(17).Items() | Where-Object { $_.Name -like '*Kindle*' } | Select-Object -First 1
if (-not $kindle) { exit 2 }
$folder = ($kindle.GetFolder.Items() | Select-Object -First 1).GetFolder
foreach ($part in ($env:KMCP_FOLDERS -split '/')) {
  $next = $folder.Items() | Where-Object { $_.Name -eq $part } | Select-Object -First 1
  if (-not $next) { exit 3 }
  $folder = $next.GetFolder
}
if ($env:KMCP_ACTION -eq 'list') {
  function List($f, $prefix, $level) {
    foreach ($i in $f.Items()) {
      if ($i.IsFolder) { if ($level -lt 2 -and $i.Name -notlike '*.sdr') { List $i.GetFolder ($prefix + $i.Name + '/') ($level + 1) } }
      else { Write-Output ($prefix + $i.Name) }
    }
  }
  List $folder '' 0
  exit 0
}
$base = [IO.Path]::GetFileNameWithoutExtension($env:KMCP_NAME)
$file = $folder.Items() | Where-Object { $_.Name -eq $env:KMCP_NAME -or $_.Name -eq $base } | Select-Object -First 1
if (-not $file) { exit 4 }
$shell.Namespace($env:KMCP_DEST).CopyHere($file, 4 + 16 + 1024)
for ($t = 0; $t -lt 60; $t++) {
  Start-Sleep -Milliseconds 500
  $f = Get-ChildItem -LiteralPath $env:KMCP_DEST -Filter ($base + '*') -ErrorAction SilentlyContinue | Select-Object -First 1
  if ($f -and $f.Length -gt 0) { Start-Sleep -Milliseconds 800; exit 0 }
}
exit 5
"""


def run_powershell(action, folders, name="", dest=""):
    if sys.platform != "win32":
        return None
    env = dict(os.environ, KMCP_ACTION=action, KMCP_FOLDERS="/".join(folders), KMCP_NAME=name, KMCP_DEST=dest)
    try:
        return subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", PS_KINDLE],
                              capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, timeout=90,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.TimeoutExpired):
        return None


def kindle_roots():
    roots = []
    if os.environ.get("KINDLE_ROOT"):
        roots.append(Path(os.environ["KINDLE_ROOT"]))
    if sys.platform == "win32":
        for letter in string.ascii_uppercase:
            root = Path(f"{letter}:\\")
            try:
                if (root / "documents").is_dir() and (root / "system").is_dir():
                    roots.append(root)
            except OSError:
                pass
    elif sys.platform == "darwin":
        roots += [p for p in Path("/Volumes").glob("Kindle*") if (p / "documents").is_dir()]
    else:
        roots += [p for p in Path("/media").glob("*/Kindle*") if (p / "documents").is_dir()]
    return roots


def fetch(which):
    """Finds a Kindle file and returns (path, where_it_came_from).
    Every read from the device keeps a copy in ~/.kindle-mcp, so things keep working with the Kindle unplugged."""
    folders, name, variable = which
    copy = APP_DIR / name
    manual = os.environ.get(variable)
    if manual and not manual.startswith("${") and Path(manual).is_file():
        return Path(manual), f"file set in {variable}"

    def keep(source):
        APP_DIR.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, copy)

    for root in kindle_roots():
        source = root.joinpath(*folders, name)
        if source.is_file():
            keep(source)
            return copy, f"Kindle at {root}"

    with tempfile.TemporaryDirectory() as tmp:
        r = run_powershell("copy", folders, name, tmp)
        if r is not None and r.returncode == 0:
            found = next(Path(tmp).glob(Path(name).stem + "*"), None)
            if found:
                keep(found)
                return copy, "Kindle connected over USB (MTP)"

    if copy.is_file():
        when = time.strftime("%Y-%m-%d %H:%M", time.localtime(copy.stat().st_mtime))
        return copy, f"last saved copy ({when}); plug in the Kindle to refresh"
    return None, None


def nice_name(file):
    name = Path(file).name
    if Path(file).suffix.lower() in BOOK_EXTENSIONS:
        name = Path(file).stem
    sample = name.endswith("_sample")
    name = re.sub(r"_sample$", "", name)
    name = re.sub(r"_[0-9A-F]{32}$", "", name)
    name = re.sub(r"_B0[A-Z0-9]{8}$", "", name)
    name = re.sub(r"-asin_[A-Z0-9]+.*$", "", name, flags=re.I)
    title, author = clean_title(name)
    text = f"{title}, {author}" if author else title
    return text + (" (sample)" if sample else "")


def is_book(path):
    parts = path.replace("\\", "/").split("/")
    if parts[0].startswith(".") or parts[0].lower() in {"dictionaries", "system"}:
        return False
    if re.fullmatch(r"[0-9a-f]{32}", Path(path).stem):
        return False
    return True


def list_files():
    for root in kindle_roots():
        docs = root / "documents"
        if docs.is_dir():
            items = []
            for p in docs.rglob("*"):
                rel = p.relative_to(docs)
                if p.is_file() and not any(part.endswith(".sdr") for part in rel.parts) and len(rel.parts) <= 3:
                    items.append(str(rel).replace("\\", "/"))
            return items, f"Kindle at {root}"
    r = run_powershell("list", ["documents"])
    if r is not None and r.returncode == 0:
        return [l.strip() for l in r.stdout.splitlines() if l.strip()], "Kindle connected over USB (MTP)"
    return None, None


def books_on_device():
    files, source = list_files()
    if files is None:
        return None, None
    books = []
    for f in files:
        if not is_book(f):
            continue
        ext = Path(f).suffix.lower()
        # over MTP, Explorer sometimes hides the extension; accept the file then
        if ext and ext not in BOOK_EXTENSIONS:
            continue
        if Path(f).name.lower().startswith("my clippings"):
            continue
        books.append({"title": nice_name(f), "file": f, "format": ext.lstrip(".") or "?"})
    seen, unique = set(), []
    for b in sorted(books, key=lambda x: x["title"].lower()):
        if b["title"].lower() not in seen:
            seen.add(b["title"].lower())
            unique.append(b)
    return unique, source
