import unittest
from unittest.mock import AsyncMock, Mock, patch

import discord

from utils import priority
from web import api, portal


class PriorityTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.bot = Mock(db=AsyncMock())
        self.bot.db.fetch_all.return_value = [{"game": "AA"}]
        self.bot.get_guild.return_value.name = "Test"
        self.send = self.bot.get_user.return_value.send = AsyncMock()
        self.award = {"id": 7, "guild_id": 1, "user_id": 2, "expires_at": 200}

    def test_staff_routes_outside_member_portal(self):
        self.assertFalse(portal.allowed("/api/queue/priority"))

    async def test_invalid_duration(self):
        request = Mock(can_read_body=True)
        with patch.object(api, "_bot", return_value=self.bot):
            for hours in (0, -1, True, 8761, 1.5):
                request.json = AsyncMock(return_value={"user_id": "123456789012345678", "hours": hours})
                self.assertEqual((await api.grant_priority(request)).status, 400)
        self.bot.db.grant_priority.assert_not_called()

    @patch("utils.priority.now", return_value=199)
    async def test_grant(self, clock):
        await priority.notify(self.bot, self.award)
        self.bot.dispatch.assert_called_once_with("ticket_queue_changed", "AA")
        self.send.assert_awaited_once()
        query, status, key = self.bot.db.execute.await_args.args
        self.assertIn("grant_dm", query)
        self.assertEqual((status, key), ("sent", 7))

    @patch("utils.priority.now", return_value=200)
    async def test_expiry_with_closed_dms(self, clock):
        self.send.side_effect = discord.Forbidden(Mock(status=403), "DM blocked")
        await priority.notify(self.bot, self.award)
        self.bot.dispatch.assert_called_once_with("ticket_queue_changed", "AA")
        query, status, key = self.bot.db.execute.await_args.args
        self.assertIn("expiry_dm", query)
        self.assertEqual((status, key), ("blocked", 7))

    async def test_other_worker_already_reserved(self):
        self.bot.db.fetch_one.return_value = None
        await priority.notify(self.bot, self.award)
        self.send.assert_not_awaited()

    async def test_helper_own_priority_does_not_block_normal_claim(self):
        normal = dict(id=1, game="AA", requester_id=5, guild_id=1, is_booster=0, priority_until=None)
        self.bot.db.open_queue.return_value = [
            dict(normal, id=2, requester_id=8, priority_until=200),
            dict(normal, id=3, requester_id=9, guild_id=2, priority_until=200),
            normal,
        ]
        self.assertFalse(await priority.waiting_ahead(self.bot.db, normal, 8))
        self.assertTrue(await priority.waiting_ahead(self.bot.db, normal, 10))
