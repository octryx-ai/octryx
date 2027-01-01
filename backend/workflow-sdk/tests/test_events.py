"""Delivery guarantees apply to an ordered batch, not to external effects."""

from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock
from uuid import UUID

from octryx_workflow import Delivery, EventStream


class EventTests(IsolatedAsyncioTestCase):
    def setUp(self):
        self.stream = EventStream(UUID(int=1), width=3)
        self.first = Delivery("one", "001", {})
        self.last = Delivery("three", "003", {})

    def test_cursor_order_and_stable_identity(self):
        self.assertEqual(self.stream.next_cursor(None), "001")
        self.assertEqual(self.stream.next_cursor("009"), "010")
        for bad in ("1234", "١", "-1", "", "x"):
            self.assertIsNone(self.stream.cursor(bad))
        with self.assertRaises(OverflowError):
            self.stream.next_cursor("999")
        with self.assertRaises(ValueError):
            self.stream.next_cursor("invalid")
        self.assertEqual(self.stream.event_id("a"), self.stream.event_id("a"))
        self.assertNotEqual(self.stream.event_id("a"), self.stream.event_id("b"))

    async def test_replay_is_exclusive_sparse_and_deduplicated(self):
        send = AsyncMock()
        after = await self.stream.replay("1", [self.first, self.last, self.last], send)
        send.assert_awaited_once_with(self.last)
        self.assertEqual(after, "003")
        self.assertEqual(await self.stream.replay(after, [], send), after)

    async def test_a_failed_send_leaves_the_previous_acknowledgement_in_force(self):
        batch = [self.first, self.last]
        with self.assertRaises(ConnectionError):
            await self.stream.replay("0", batch, AsyncMock(side_effect=[None, ConnectionError()]))
        send = AsyncMock()
        self.assertEqual(await self.stream.replay("0", batch, send), "003")
        self.assertEqual(send.await_count, 2)

    async def test_a_conflicting_batch_cannot_advance_the_acknowledgement(self):
        for second in (self.first, Delivery("other", "003", {}), Delivery("three", "004", {})):
            with self.assertRaises(ValueError):
                await self.stream.replay("0", [self.last, second], AsyncMock())
