"""Native contract checks run locally without a host or any network access."""

import re
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch

from octryx_connectors import Extension, Provider
from octryx_connectors.contracts import check_installed, validate_provider
from octryx_connectors.local import remove


async def read(db, run, names):
    raise AssertionError("Validation must never call a provider operation")


def spec(point, version=1):
    return Provider("example", "Example", extensions=(Extension(point, "adapter", version),))


class ContractTests(unittest.TestCase):
    def test_missing_module_does_not_fall_back(self):
        with self.assertRaisesRegex(ValueError, "review.specification"):
            validate_provider(spec("review.specification"), "missing_example_provider")

    def test_signature_and_exact_supported_version(self):
        with patch("octryx_connectors.contracts.import_module", return_value=SimpleNamespace(read_pages=read)):
            validate_provider(spec("review.specification"), "example")
            with self.assertRaisesRegex(ValueError, "Unsupported"):
                validate_provider(spec("review.specification", 2), "example")
            with self.assertRaisesRegex(ValueError, "Unknown"):
                validate_provider(spec("custom.unsupported"), "example")

    def test_malformed_known_contracts_are_rejected_at_preflight(self):
        examples = [
            ("work.events", {"INCIDENT_TYPES": "event"}),
            ("workflow.rules", {"CONDITIONS": {"notes.changed": "work_state"}}),
            ("knowledge.source", {"KIND": SimpleNamespace(kind="another")}),
            ("knowledge.records", {"extract": lambda text: []}),
            ("review.specification", {"read_pages": lambda db, run, names: ([], [])}),
            ("review.tickets", {"projects": read, "fetch": read}),
            ("code_intelligence.evidence", {"locate": lambda a, b, c: None, "read": read, "source_url": str}),
            ("channels.reply", {"COMMENT_TOOL": "reply", "decide": read}),
            ("workflow.start", {"SOURCE": "other", "PROJECT": re.compile("x"), "LABEL": "Example"}),
            ("tools.policy", {}),
        ]
        for point, exports in examples:
            with self.subTest(point=point), patch("octryx_connectors.contracts.import_module",
                                                  return_value=SimpleNamespace(**exports)):
                with self.assertRaisesRegex(ValueError, point):
                    validate_provider(spec(point), "example")

    def test_check_distinguishes_missing_mismatched_and_duplicate_entries(self):
        entry = Mock(module="example")
        entry.name = "example"
        entry.load.return_value = Provider("example", "Example")
        with patch("octryx_connectors.contracts.entry_points", return_value=[entry, entry]):
            with self.assertRaisesRegex(ValueError, "Duplicate"):
                check_installed()
            with self.assertRaisesRegex(ValueError, "not installed"):
                check_installed("absent")
        entry.load.return_value = Provider("other", "Other")
        with patch("octryx_connectors.contracts.entry_points", return_value=[entry]):
            with self.assertRaisesRegex(ValueError, "Invalid"):
                check_installed()

    def test_remove_never_owns_an_unmarked_directory(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "other"
            path.write_text("preserve")
            with self.assertRaisesRegex(ValueError, "managed"):
                remove("example", Path(tmp))
            self.assertEqual(path.read_text(), "preserve")


class ContributionTests(unittest.TestCase):
    def test_refuse_malformed_declarations_before_activation(self):
        for point, values in (
            ("knowledge.read_search", {"SEARCH_PATH": "//outside.example/search"}),
            ("connections.signin", {"KEY": "example", "MODES": {"basic": ("other_user", None)}, "LABELS": {}}),
            ("tools.policy", {"SEED_BINDINGS": {"ticket.read": None}}),
            ("tools.policy", {"SEAT_ANALYSIS_TOOLS": ("undeclared",)}),
        ):
            with self.subTest(point=point), patch(
                "octryx_connectors.contracts.import_module", return_value=SimpleNamespace(**values)
            ), self.assertRaisesRegex(ValueError, point):
                validate_provider(spec(point), "example")
