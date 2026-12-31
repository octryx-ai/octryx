"""The Jinja templates shared by the server-rendered pages."""

import os
from pathlib import Path

from fastapi.templating import Jinja2Templates

templates = Jinja2Templates(directory=str(Path(__file__).parent / "templates"))


def local_demo() -> bool:
    # A notice only; it changes no behaviour.
    return os.environ.get("OCTRYX_DEMO_NOTICE") == "1"


templates.env.globals["local_demo"] = local_demo
