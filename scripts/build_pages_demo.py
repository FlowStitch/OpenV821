#!/usr/bin/env python3
"""Build the static demonstration at docs/ for a project-relative Pages URL."""
from pathlib import Path
from shutil import copyfile

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "firmware/sd-card/FastIoT_factoryTest/www"
FIXTURES = ROOT / "assets/console-fixture"
SITE = ROOT / "site"
DOCS = ROOT / "docs"
DEMO = DOCS / "demo"
POLICY = ("<meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'self'; "
          "connect-src 'none'; img-src 'self' data:; object-src 'none'; base-uri 'none'; form-action 'none'\">")


def site_html(input_path, output_path):
    html = input_path.read_text(encoding="utf-8")
    html = html.replace("<head>", "<head>\n" + POLICY, 1)
    html = html.replace('="/ui/', '="./ui/').replace('="/showcase"', '="./showcase.html"')
    html = html.replace('="/showcase.', '="./showcase.').replace('href="/"', 'href="./index.html"')
    html = html.replace("Fixture preview", "Synthetic demo").replace("Synthetic frame", "Synthetic still")
    output_path.write_text(html, encoding="utf-8", newline="\n")


def main():
    (DEMO / "ui").mkdir(parents=True, exist_ok=True)
    (DOCS / ".nojekyll").touch()
    for name in ("index.html", "site.css"):
        copyfile(SITE / name, DOCS / name)
    copyfile(ROOT / "assets/pcb-uart.jpg", DOCS / "board-uart.jpg")
    site_html(WEB / "index.html", DEMO / "index.html")
    site_html(FIXTURES / "showcase.html", DEMO / "showcase.html")
    for name in ("workshop.jpg", "showcase.css", "showcase.js"):
        copyfile(FIXTURES / name, DEMO / name)
    for name in ("theme.css", "console.css", "console.js", "icons.svg"):
        copyfile(WEB / "ui" / name, DEMO / "ui" / name)
    components = (WEB / "ui/components.js").read_text(encoding="utf-8").replace('"/ui/icons.svg#"', '"./ui/icons.svg#"')
    (DEMO / "ui/components.js").write_text(components, encoding="utf-8", newline="\n")
    copyfile(SITE / "demo-api.js", DEMO / "ui/api.js")


if __name__ == "__main__":
    main()
