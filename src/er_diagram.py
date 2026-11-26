"""Render docs/er_diagram.mmd (Mermaid) to docs/er_diagram.png using the public mermaid.ink service.

GitHub also renders the Mermaid block in docs/er_diagram.md directly, so this step is optional.
"""
import base64
import urllib.request

from . import config


def draw():
    src = (config.ROOT / "docs" / "er_diagram.mmd").read_text()
    code = base64.urlsafe_b64encode(src.encode()).decode()
    url = f"https://mermaid.ink/img/{code}?type=png&bgColor=white&width=2200"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    (config.ROOT / "docs" / "er_diagram.png").write_bytes(urllib.request.urlopen(req, timeout=60).read())


if __name__ == "__main__":
    draw()
