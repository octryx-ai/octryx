import re
from pathlib import Path

import pytest

TEMPLATES = Path(__file__).resolve().parents[2] / "app" / "web" / "templates"
FONTS_CSS = "/admin/static/chat/fonts/fonts.css"
EXTERNAL = re.compile(
    r"<(?:link|script)\b[^>]*\b(?:href|src)\s*=\s*[\"']?(?:https?:)?//[^\"'\s>]+"
    r"|(?:@import\s+(?:url\(\s*)?|url\(\s*)[\"']?(?:https?:)?//[^\"')\s]+",
    re.IGNORECASE,
)


def test_server_rendered_pages_load_nothing_from_another_host():
    found = {
        page.name: EXTERNAL.findall(page.read_text(encoding="utf-8"))
        for page in sorted(TEMPLATES.glob("*.html"))
    }
    assert {name: hits for name, hits in found.items() if hits} == {}
    for name in ("base.html", "login.html", "oauth_consent.html"):
        assert f'href="{FONTS_CSS}"' in (TEMPLATES / name).read_text(encoding="utf-8"), name


@pytest.mark.asyncio
async def test_login_page_uses_the_self_hosted_fonts(client):
    response = await client.get("/admin/login", follow_redirects=False)

    assert response.status_code == 200
    assert FONTS_CSS in response.text
    assert "fonts.googleapis.com" not in response.text
    assert "fonts.gstatic.com" not in response.text
