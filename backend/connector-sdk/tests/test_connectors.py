"""Run against a built SDK wheel in an environment without the server."""

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from octryx_connectors import Connector, Item, WorkFeed, discover
from octryx_connectors.cli import scaffold
from octryx_connectors.provider import Provider


def feed():
    return WorkFeed("read", lambda row: Item(row["id"], "Title", "New"), path="/items")


class TestPackages(unittest.TestCase):
    def test_governed_read_requires_tool_ownership(self):
        with self.assertRaisesRegex(ValueError, "owner"):
            Provider("example", "Example", governed_read=("unrelated", "example:Read"))

    def test_version_and_identity(self):
        for key in ["jira", "platform", "a" * 25, "Bad", "../escape"]:
            with self.assertRaises(ValueError):
                Connector(key, "Example", "1.0.0", feed())
        with self.assertRaises(ValueError):
            Connector("tracker", "Tracker", "1.0.0", feed(), api_version=2)

    def test_network_destinations_stay_in_host(self):
        for path in ("https://example.org", "//example.org", "/../admin", "/items?token=123"):
            with self.assertRaises(ValueError):
                WorkFeed("read", Item, path=path)
        definition = Connector("tracker", "Tracker", "1.0.0", feed()).definition()
        self.assertFalse(definition["is_active"])
        self.assertEqual(definition["operations"], [{"method": "GET", "path": "/items", "op_key": "read"}])

    def test_bad_results(self):
        with self.assertRaises(ValueError):
            feed().items([{"id": "x"}, {"id": "x"}])
        for url in ("javascript:bad", "https://", "https://user:pass@example.org"):
            with self.assertRaises(ValueError):
                Item("x", "Title", "open", url=url)

    def test_bad_packages_do_not_mask_valid_connectors(self):
        valid = Connector("tracker", "Tracker", "1.0.0", feed())
        blocked = Mock()
        points = [SimpleNamespace(name=key, load=blocked) for key in ("taken", "repeat", "repeat")]
        points.extend([SimpleNamespace(name="tracker", load=lambda: valid),
                       SimpleNamespace(name="wrong", load=lambda: valid),
                       SimpleNamespace(name="broken", load=Mock(side_effect=RuntimeError("private")))])
        errors = []
        with patch("octryx_connectors.entry_points", return_value=points):
            with self.assertRaises(ValueError):
                discover(reserved=["taken"])
            result = discover(reserved=["taken"], on_error=lambda key, reason: errors.append((key, reason)))
        self.assertEqual(result, {"tracker": valid})
        self.assertNotIn("private", str(errors))
        self.assertEqual({key for key, _ in errors}, {"wrong", "taken", "broken", "repeat"})
        blocked.assert_not_called()

    def test_scaffold_never_overwrites(self):
        with tempfile.TemporaryDirectory() as root:
            package = scaffold("tracker", Path(root))
            self.assertIn("octryx.connectors", (package / "pyproject.toml").read_text())
            with self.assertRaises(FileExistsError):
                scaffold("tracker", Path(root))


class TestCapabilities(unittest.TestCase):
    def test_full_scaffold_is_valid_and_restricted(self):
        import runpy

        with tempfile.TemporaryDirectory() as root:
            package = scaffold("team_feed", Path(root), full=True)
            spec = runpy.run_path(str(package / "octryx_connector_team_feed.py"))["CONNECTOR"]
            self.assertEqual(set(spec.capabilities), {"knowledge", "work", "actions", "read", "events", "mcp"})
            self.assertEqual(spec.knowledge.config(spec.key)["connector_key"], "team-feed")
            self.assertEqual(spec.knowledge.config(spec.key)["scope"]["visibility"], "restricted")
            self.assertFalse(spec.definition()["is_active"])
            self.assertEqual(spec.definition()["operations"][1]["method"], "POST")

    def test_feeds_never_bind_to_writes_or_ambiguous_routes(self):
        from octryx_connectors import KnowledgeFeed, Operation

        operation = Operation("read", "/items", "POST")
        with self.assertRaises(ValueError):
            Connector("tracker", "Tracker", "1.0.0", operations=(operation, operation))
        with self.assertRaises(ValueError):
            Connector("tracker", "Tracker", "1.0.0", feed(), operations=(operation,))
        with self.assertRaises(ValueError):
            Connector("tracker", "Tracker", "1.0.0", operations=(operation,),
                      knowledge=KnowledgeFeed("read", "id", "title", "revision", "body"))
        with self.assertRaises(ValueError):
            Operation("other", "https://example.org/path")
