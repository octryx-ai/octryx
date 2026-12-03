"""Checkouts and Work items whose packs were frozen from the pre-map pack (origin/0.0.3 846af657) in
fixtures/context_pack/pre_map2.json; the generator ran these same builders against that code."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from tests.test_context_pack import ITEM, ORDERS, ROUTES, TEST

FASTAPI_APP = Path(__file__).parent / "fixtures" / "codemap" / "fastapi_app"
EXPECTED = Path(__file__).parent / "fixtures" / "context_pack" / "pre_map2.json"
LEDGER = ["alpha", "bravo", "charlie", "delta", "echo", "foxtrot", "golf", "hotel", "india", "juliet", "kilo", "lima"]
OTHER = [*LEDGER, "mike", "november", "oscar", "papa", "quebec", "romeo", "sierra", "tango", "uniform", "victor",
         "whiskey", "xray", "yankee", "zulu", "amber", "basil", "cedar", "daisy", "ember", "fable", "garnet", "hazel",
         "iris", "jasper", "koala", "lotus", "maple", "nectar"]
ROUNDING = ("from shop.orders import refund_payment\n\n\ndef test_partial_refunds_are_rounded_to_cents():\n"
            "    assert refund_payment(1)\n")


def _write(root: Path, files: dict[str, str]) -> None:
    for name, text in files.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text, encoding="utf-8")


def _commit(root: Path) -> Path:
    for args in (["init", "-q"], ["add", "-A"], ["-c", "user.name=t", "-c", "user.email=t@t.invalid", "commit", "-qm",
                                                "base"]):
        subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True)
    return root


def _shop(root: Path, extra: dict[str, str]) -> Path:
    _write(root, {"shop/routes.py": ROUTES, "shop/orders.py": ORDERS, "shop/auth.py": "def current_customer():\n"
                  "    return 1\n", "tests/test_orders.py": TEST, "README.md": "Shop\n", **extra})
    return _commit(root)


def _ledger(root: Path) -> Path:
    _write(root, {"billing/__init__.py": "", "billing/ledger.py": "".join(
        f"def refund_ledger_{word}():\n    return 1\n\n\n" for word in LEDGER), "billing/other.py": "".join(
        f"def {word}_{other}_value():\n    return 2\n\n\n" for word in OTHER for other in OTHER[:2]),
        "billing/jobs.py": "def run_all():\n" + "".join(f"    refund_ledger_{word}()\n" for word in LEDGER)})
    return _commit(root)


def _request(**item: object) -> dict:
    return {"phase": "implement", "app_folder": ".", "item": item}


def cases(base: Path) -> list[tuple[str, Path, dict]]:
    shop = _shop(base / "shop", {})
    rounding = _shop(base / "rounding", {"tests/test_rounding.py": ROUNDING})
    steps = _shop(base / "steps", {"shop/steps.py": "".join(
        f"def refund_payment_step_{index}(order_id):\n    return cancel_order(order_id)\n\n" for index in range(400))})
    app = base / "fastapi_app"
    shutil.copytree(FASTAPI_APP, app, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    _commit(app)
    ledger = _ledger(base / "ledger")
    return [
        ("shop-item", shop, _request(**ITEM)),
        ("shop-prose", shop, _request(title="Make the shop faster", description="Customers wait too long.")),
        ("shop-paths", shop, _request(title="Tighten the login", description="Nothing here names code.",
                                      paths=["shop/au*.py", "shop/new.py"])),
        ("shop-weak", shop, _request(title="Partial refund payments are rounded to cents",
                                     description="A partial refund rounds half up.")),
        ("shop-route", shop, _request(**{**ITEM, "description": "Route: POST /orders/{order_id}/cancel"})),
        ("rounding", rounding, _request(title="Partial refund payments are rounded to cents",
                                        description="`refund_payment` rounds half up.")),
        ("steps-cap", steps, _request(**{**ITEM, "description": " ".join(
            f"`refund_payment_step_{index}`" for index in range(400))})),
        ("app-callers", app, _request(title="Items", description="`normalize_name` and `slugify` drop accents.")),
        ("app-tests", app, _request(title="Items", description="`get_item` returns a copy.")),
        ("app-routes", app, _request(title="Items", description="`clear_cache` and `ping` log their caller.")),
        ("app-full-path", app, _request(title="Items", description="POST /api/v1/items/ rejects an empty name.")),
        ("app-router-path", app, _request(title="Items", description="GET /items/{item_id} returns a copy.")),
        ("ledger-words", ledger, _request(title="Refund ledger entries twice",
                                          description="The refund ledger books each entry twice.")),
    ]


# Left out: what differs per run or checkout (timing; the fingerprint, which also hashes the checkout folder's mtime)
# and what did not exist before the map (`source`, `paths`).
def frozen(event: dict) -> dict:
    return {key: value for key, value in event.items() if key not in ("ms", "fingerprint", "source", "paths")}
