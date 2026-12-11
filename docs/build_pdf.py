"""Builds a PDF of each document in this folder: uv run --with markdown python docs/build_pdf.py [design service]

Each Markdown file becomes HTML with its figures (figures/*.svg) inlined, so they stay vector graphics, and headless
Chrome prints it to <name>.pdf. Redraw the figures first after changing them: python docs/figures/make_figures.py.
Chrome is found on PATH, at its usual Windows or macOS place, or at $CHROME."""

import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import markdown

DOCS = Path(__file__).parent
DEFAULT = ("design", "service")
CHROME_PLACES = (
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
)
# A4 with 2 cm margins and 10 pt Arial: the brief's page limit counts A4 pages.
CSS = """
@page { size: A4; margin: 2cm; }
body { font-family: Arial, Helvetica, sans-serif; font-size: 10pt; line-height: 1.3; color: #111827; }
h1 { font-size: 17pt; margin: 0 0 8pt; }
h2 { font-size: 13pt; margin: 10pt 0 4pt; break-after: avoid; }
h3 { font-size: 11pt; margin: 8pt 0 3pt; break-after: avoid; }
p, ul, ol { margin: 0 0 5pt; }
li { margin-bottom: 1pt; }
table { border-collapse: collapse; width: 100%; margin: 4pt 0 8pt; font-size: 9pt; }
th, td { border: 1px solid #D1D5DB; padding: 3pt 5pt; vertical-align: top; text-align: left; }
th { background: #F3F4F6; }
code { font-family: Consolas, "Courier New", monospace; font-size: 9pt; }
pre { background: #F9FAFB; border: 1px solid #E5E7EB; padding: 5pt 7pt; font-size: 8.5pt; line-height: 1.3;
      break-inside: avoid; white-space: pre-wrap; }
pre code { font-size: 8.5pt; }
figure { margin: 6pt 0 10pt; break-inside: avoid; }
figure svg { width: 100%; height: auto; display: block; }
figcaption { font-size: 9pt; color: #4B5563; margin-top: 3pt; }
"""
FIGURE = re.compile(r'<p><img alt="([^"]*)" src="figures/([\w-]+)\.svg" ?/?></p>')


def chrome() -> str:
    for found in (os.environ.get("CHROME"), shutil.which("chrome"), shutil.which("google-chrome"), *CHROME_PLACES):
        if found and Path(found).exists():
            return found
    sys.exit("Chrome not found: set CHROME to its path")


def figure(match: re.Match) -> str:
    caption, name = match.groups()
    svg = (DOCS / "figures" / f"{name}.svg").read_text(encoding="utf-8")
    svg = re.sub(r' width="\d+" height="\d+"', "", svg, count=1)  # sized by the page through the CSS
    return f"<figure>{svg}<figcaption>{caption}</figcaption></figure>"


def html(name: str) -> str:
    text = (DOCS / f"{name}.md").read_text(encoding="utf-8")
    body = markdown.markdown(text, extensions=["tables", "fenced_code"])
    body = FIGURE.sub(figure, body)
    title = text.splitlines()[0].lstrip("# ")
    return f'<!DOCTYPE html><html lang="ru"><head><meta charset="utf-8"><title>{title}</title><style>{CSS}</style>' \
        f"</head><body>{body}</body></html>"


def build(name: str, browser: str) -> Path:
    out = DOCS / f"{name}.pdf"
    with tempfile.TemporaryDirectory() as tmp:
        page = Path(tmp) / f"{name}.html"
        page.write_text(html(name), encoding="utf-8")
        subprocess.run(
            [browser, "--headless=new", "--disable-gpu", "--no-pdf-header-footer", f"--user-data-dir={tmp}/profile",
             f"--print-to-pdf={out}", page.as_uri()],
            check=True, capture_output=True,
        )
    return out


if __name__ == "__main__":
    browser = chrome()
    for name in sys.argv[1:] or DEFAULT:
        if (DOCS / f"{name}.md").exists():
            print(build(name, browser))
