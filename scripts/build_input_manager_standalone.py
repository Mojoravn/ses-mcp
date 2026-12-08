"""Build one self-contained SES Input Studio HTML file for direct browser use."""

from __future__ import annotations

import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "web" / "input-manager"
OUTPUT = ROOT / "SES Input Studio.html"


def main() -> None:
    html = (SOURCE / "index.html").read_text(encoding="utf-8")
    styles = "\n".join(
        (SOURCE / name).read_text(encoding="utf-8")
        for name in ("styles.css", "forms.css", "form1.css", "form3.css", "form6.css", "form6-partial.css", "fan-editor.css", "impulse-editor.css", "ec-zone-editor.css")
    )
    scripts = "\n".join(
        (SOURCE / name).read_text(encoding="utf-8")
        for name in ("conversions.js", "form-catalog.js", "input-parser.js", "app.js")
    )

    html = re.sub(r'\s*<link rel="stylesheet" href="(?:styles|forms|form1|form3|form6|form6-partial|fan-editor|impulse-editor|ec-zone-editor)\.css[^\"]*">', "", html)
    html = re.sub(r'\s*<script src="(?:conversions|form-catalog|input-parser|app)\.js[^\"]*"></script>', "", html)
    html = html.replace("</head>", f"  <style>\n{styles}\n  </style>\n</head>")
    html = html.replace("</body>", f"  <script>\n{scripts}\n  </script>\n</body>")
    OUTPUT.write_text(html, encoding="utf-8")
    print(f"Built {OUTPUT}")


if __name__ == "__main__":
    main()
