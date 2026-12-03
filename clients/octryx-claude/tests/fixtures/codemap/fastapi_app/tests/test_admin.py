import unittest

from app.routers.admin import clear_cache


class AdminTest(unittest.TestCase):
    def test_clear_cache(self) -> None:
        self.assertEqual(clear_cache(), 0)
