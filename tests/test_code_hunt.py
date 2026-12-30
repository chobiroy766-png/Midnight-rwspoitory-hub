import asyncio
import json
import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from cogs.code_hunt import CodeHunt, HuntError
from utils import code_hunt as H


def settings(**patches):
    return H.normalize({**H.DEFAULTS, "riddle": "Who am I?", "code": "theanswer", "role_id": "123", **patches})


def hunt(**patches):
    return {"id": 1, "guild_id": 5, "settings": json.dumps(settings()), "code": "theanswer", "status": "active",
            "ends_at": 2000, "ended_at": 1000, "winner_id": 7, "announcement_id": None,
            "winner_message_id": None, **patches}


class SettingsTests(unittest.TestCase):
    def test_normalizes_multiword_answer_and_prefix(self):
        self.assertEqual(H.normalize_code(" ? Fuuka Akitsuki "), "fuukaakitsuki")
        self.assertEqual(settings(code="? The Answer")["code"], "theanswer")

    def test_invalid_settings_are_rejected(self):
        for values in ({"copies": 0}, {"copies": True}, {"hours": 721}, {"role_days": 0},
                       {"difficulty": "unknown"}, {"code": "@everyone"}, {"role_id": "abc"},
                       {"role_id": "123", "temporary_role_id": "123"}, {"spoiler": "false"},
                       {"excluded_channel_ids": [None]}, {"riddle": "x" * 2001}):
            with self.subTest(values=values), self.assertRaises((ValueError, TypeError)):
                settings(**values)

    def test_channel_exclusions_are_deduplicated(self):
        self.assertEqual(settings(excluded_channel_ids=[123, "123", "456"])["excluded_channel_ids"], ["123", "456"])

    def test_direct_gif_and_image_links_are_supported(self):
        for url in ('https://media.tenor.com/example/tenor.gif', 'https://cdn.discordapp.com/image.png?ex=123'):
            self.assertEqual(settings(winner_media_url=url)['winner_media_url'], url)
        for url in ('http://example.com/image.gif', 'https://tenor.com/view/example', 'javascript:alert(1)', 'https://user:pass@example.com/image.gif'):
            with self.subTest(url=url), self.assertRaises(ValueError):
                settings(winner_media_url=url)

    def test_winner_gif_persists_in_initial_and_delivered_embeds(self):
        bot = Mock()
        bot.get_guild.return_value = None
        cog = CodeHunt(bot)
        row = hunt(status='won', settings=json.dumps(settings(winner_media_url='https://example.com/celebrate.gif')))
        for delivered in (False, True):
            embed = cog.winner_embed(row, delivered).to_dict()
            self.assertEqual(embed['image']['url'], 'https://example.com/celebrate.gif')
            self.assertNotIn('theanswer', json.dumps(embed))
            self.assertEqual(embed['fields'][1]['name'], '✅ Rewards delivered' if delivered else '⏳ Delivering rewards')

    def test_mobile_tenor_banner_in_saved_settings_and_existing_round(self):
        source = 'https://media1.tenor.com/m/qqd8X5RAAQMAAAAd/jose-mourinho.gif'
        expected = 'https://media.tenor.com/qqd8X5RAAQMAAAAd/tenor.gif'
        self.assertEqual(settings(winner_media_url=source)['winner_media_url'], expected)
        row = hunt(settings=json.dumps({**settings(), 'winner_media_url': source}))
        self.assertEqual(CodeHunt(Mock()).winner_embed(row, True).image.url, expected)

    def test_public_embeds_do_not_leak_answer(self):
        cog = CodeHunt(Mock())
        for status in ("active", "won", "cancelled", "expired", "failed"):
            embed = cog.embed(hunt(status=status)).to_dict()
            self.assertNotIn("theanswer", json.dumps(embed))

    def test_channel_selection_excludes_private_nsfw_and_announcement_channels(self):
        def channel(cid, public=True, send=True, nsfw=False, news=False):
            c = Mock(id=cid)
            c.permissions_for.side_effect = lambda who: SimpleNamespace(view_channel=public if who == 'audience' else True,
                                                                        send_messages=send, read_message_history=True)
            c.is_nsfw.return_value = nsfw
            c.is_news.return_value = news
            return c
        guild = SimpleNamespace(me='bot', default_role='audience', get_role=lambda _: None,
                                text_channels=[channel(1), channel(2, public=False), channel(3, send=False),
                                               channel(4, nsfw=True), channel(5, news=True), channel(6), channel(H.CHANNEL_ID)])
        self.assertEqual([c.id for c in CodeHunt(Mock()).channels(guild, settings(excluded_channel_ids=['6']))], [1])


class LifecycleTests(unittest.IsolatedAsyncioTestCase):
    def cog(self):
        self.db = SimpleNamespace(fetch_one=AsyncMock(), fetch_all=AsyncMock(return_value=[]), execute=AsyncMock(), audit=AsyncMock(),
                                  get_value=AsyncMock(return_value=None), set_value=AsyncMock(), delete_value=AsyncMock())
        self.bot = Mock(db=self.db)
        return CodeHunt(self.bot)

    async def test_only_one_concurrent_attempt_is_finalized(self):
        cog = self.cog()
        active = hunt()
        async def claim(*_):
            if active['status'] != 'active':
                return None
            active['status'] = 'won'
            return active
        cog.finalize = AsyncMock()
        def message(uid):
            return SimpleNamespace(author=SimpleNamespace(bot=False, id=uid), guild=SimpleNamespace(id=5),
                                   channel=SimpleNamespace(id=H.CHANNEL_ID), content='?TheAnswer', id=100 + uid, delete=AsyncMock())
        with patch('cogs.code_hunt.config.GUILD_ID', 5), patch.object(H, 'active', AsyncMock(return_value=active)), patch.object(H, 'claim', claim):
            await asyncio.gather(*(cog.on_message(message(i)) for i in range(10, 30)))
        cog.finalize.assert_awaited_once()

    async def test_answer_in_another_channel_is_ignored(self):
        cog = self.cog()
        message = SimpleNamespace(author=SimpleNamespace(bot=False), guild=SimpleNamespace(id=5), channel=SimpleNamespace(id=999))
        await cog.on_message(message)
        self.db.fetch_one.assert_not_awaited()

    async def test_unrelated_or_wrong_code_is_ignored(self):
        cog = self.cog()
        message = SimpleNamespace(author=SimpleNamespace(bot=False, id=7), guild=SimpleNamespace(id=5),
                                  channel=SimpleNamespace(id=H.CHANNEL_ID), content='?wrong')
        with patch('cogs.code_hunt.config.GUILD_ID', 5), patch.object(H, 'active', AsyncMock(return_value=hunt())):
            await cog.on_message(message)
        self.db.fetch_one.assert_not_awaited()

    async def test_exact_prefixed_code_only_in_round_channel(self):
        for test_mode in (True, False):
            row = hunt(settings=json.dumps(settings(test_mode=test_mode)))
            target = H.channel_id(json.loads(row['settings']))
            other = H.CHANNEL_ID if test_mode else H.TEST_CHANNEL_ID
            for channel, content in [(target, 'theanswer'), (target, '??theanswer'), (target, '?the answer'),
                                     (target, '?wrong'), (target, '?theanswer extra'), (other, '?theanswer'),
                                     (target, '?TheAnswer')]:
                cog = self.cog()
                msg = SimpleNamespace(author=SimpleNamespace(bot=False, id=7), guild=SimpleNamespace(id=5),
                                      channel=SimpleNamespace(id=channel), content=content)
                with self.subTest(test_mode=test_mode, channel=channel, content=content), patch(
                        'cogs.code_hunt.config.GUILD_ID', 5), patch.object(H, 'active', AsyncMock(return_value=row)), patch.object(
                        H, 'claim', AsyncMock(return_value=None)) as claim:
                    await cog.on_message(msg)
                    if channel == target and content == '?TheAnswer':
                        claim.assert_awaited_once_with(self.db, row['id'], 7, '?TheAnswer')
                    else:
                        claim.assert_not_awaited()

    async def test_unrelated_reward_command_is_suppressed_in_the_round_channel(self):
        from cogs.claims import Claims
        cog = self.cog()
        msg = SimpleNamespace(author=SimpleNamespace(bot=False, id=7), guild=SimpleNamespace(id=5),
                              channel=SimpleNamespace(id=H.TEST_CHANNEL_ID), content='?bonus')
        with patch('cogs.claims.C.parse', return_value='bonus'), patch.object(
                H, 'active', AsyncMock(return_value=hunt(settings=json.dumps(settings(test_mode=True))))), patch(
                'cogs.claims.C.claim', new_callable=AsyncMock) as claim:
            await Claims(cog.bot).on_message(msg)
            claim.assert_not_awaited()

    def test_test_round_has_no_discovery_posts_and_conceals_role_ids(self):
        cog = self.cog()
        cog.target = Mock(return_value=SimpleNamespace(id=H.TEST_CHANNEL_ID))
        s = settings(test_mode=True, temporary_role_id='456')
        self.assertEqual(cog.channels(Mock(), s), [])
        embed = str(cog.embed(hunt(settings=json.dumps(s))).to_dict())
        self.assertIn(str(H.TEST_CHANNEL_ID), embed)
        self.assertNotIn('<@&', embed)
        self.assertNotIn(s['code'], embed)

    async def test_message_cleanup_is_recorded_after_success(self):
        cog = self.cog()
        self.db.fetch_all.return_value = [{'channel_id': 9, 'message_id': 8}]
        msg = Mock(delete=AsyncMock())
        self.bot.get_channel.return_value.get_partial_message.return_value = msg
        self.assertTrue(await cog.remove_hidden(hunt()))
        msg.delete.assert_awaited_once()
        self.db.execute.assert_awaited_once()

    async def test_existing_temporary_role_is_kept_on_expiry(self):
        cog = self.cog()
        self.db.fetch_all.return_value = [{'guild_id': 5, 'user_id': 7, 'role_id': 123, 'hunt_id': 1, 'keep_existing': True}]
        member = Mock(remove_roles=AsyncMock())
        self.bot.get_guild.return_value.get_member.return_value = member
        await cog.expire_roles()
        member.remove_roles.assert_not_awaited()
        self.db.execute.assert_awaited_once()

    async def test_expired_role_is_removed(self):
        cog = self.cog()
        self.db.fetch_all.return_value = [{'guild_id': 5, 'user_id': 7, 'role_id': 123, 'hunt_id': 1, 'keep_existing': False}]
        self.db.fetch_one.return_value = None
        member = Mock(remove_roles=AsyncMock())
        self.bot.get_guild.return_value.get_member.return_value = member
        await cog.expire_roles()
        member.remove_roles.assert_awaited_once()

    async def test_later_reward_protects_role_from_early_removal(self):
        cog = self.cog()
        self.db.fetch_all.return_value = [{'guild_id': 5, 'user_id': 7, 'role_id': 123, 'hunt_id': 1, 'keep_existing': False}]
        self.db.fetch_one.return_value = {'hunt_id': 2}
        member = Mock(remove_roles=AsyncMock())
        self.bot.get_guild.return_value.get_member.return_value = member
        await cog.expire_roles()
        member.remove_roles.assert_not_awaited()

    async def test_launch_failure_rolls_back_hunt_and_own_posts(self):
        cog = self.cog()
        cog.target = Mock(return_value=Mock(guild=Mock(id=5)))
        post = Mock(delete=AsyncMock())
        channel = Mock(send=AsyncMock(return_value=post))
        cog.validate = Mock(return_value=[channel, channel])
        cog.channel_state = AsyncMock(return_value={'locked': False})
        self.db.fetch_one.return_value = hunt(status='preparing')
        self.db.execute.side_effect = RuntimeError('simulated DB outage')
        with patch.object(H, 'settings', AsyncMock(return_value=settings())), patch.object(H, 'active', AsyncMock(return_value=None)), patch.object(H, 'finish', AsyncMock()) as finish:
            with self.assertRaises(HuntError):
                await cog.launch(7)
        finish.assert_awaited_once_with(self.db, 1, 'failed')
        post.delete.assert_awaited_once()

    async def test_clear_refuses_to_delete_during_an_active_hunt(self):
        cog = self.cog()
        cog.target = Mock(return_value=Mock(guild=Mock(id=5)))
        with patch.object(H, 'active', AsyncMock(return_value=hunt())):
            with self.assertRaises(HuntError):
                await cog.clear_channel(7)
        self.db.execute.assert_not_awaited()
        self.assertIsNone(cog.clear_task)

    async def test_clear_deletes_old_messages_singly_and_recent_messages_in_bulk(self):
        cog = self.cog()
        old = Mock(created_at=datetime.now(timezone.utc) - timedelta(days=30), delete=AsyncMock())
        recent = [Mock(created_at=datetime.now(timezone.utc), delete=AsyncMock()) for _ in range(2)]
        async def history(**kwargs):
            self.assertIsNone(kwargs['limit'])
            self.assertEqual(kwargs['before'].id, 123)
            for message in [old, *recent]:
                yield message
        channel = Mock(history=history, delete_messages=AsyncMock())
        job = {'status': 'running', 'cutoff': '123', 'deleted': 0}
        await cog._clear_channel(channel, 7, job)
        old.delete.assert_awaited_once()
        channel.delete_messages.assert_awaited_once()
        self.assertEqual(job['deleted'], 3)
        self.assertEqual(job['status'], 'completed')

    async def test_clear_keeps_rewards_retrying_without_recreating_deleted_posts(self):
        cog = self.cog()
        cog.remove_hidden = AsyncMock(return_value=True)
        cog.rewards = AsyncMock(return_value=True)
        cog.target = Mock()
        await cog.finalize(hunt(status='won', messages_cleared=True))
        cog.target.assert_not_called()
        cog.rewards.assert_awaited_once()

    async def test_interrupted_clear_is_reported_after_restart(self):
        cog = self.cog()
        self.db.get_value.return_value = json.dumps({'status': 'running', 'deleted': 42})
        with patch.object(H, 'setup', AsyncMock()), patch.object(cog.sweep, 'start'):
            await cog.cog_load()
        value = json.loads(self.db.set_value.call_args.args[1])
        self.assertEqual(value['status'], 'interrupted')
        self.assertEqual(value['deleted'], 42)

    async def test_launch_is_blocked_while_channel_is_locked(self):
        cog = self.cog()
        cog.channel_state = AsyncMock(return_value={'locked': True})
        with self.assertRaises(HuntError):
            await cog.launch(7)
        self.db.fetch_one.assert_not_awaited()

    async def test_lock_unlock_restores_previous_permissions_and_keeps_unrelated_bits(self):
        import discord
        import config
        cog = self.cog()
        saved = {}
        self.db.get_value.side_effect = lambda key: saved.get(key)
        async def set_value(key, value): saved[key] = value
        async def delete_value(key): saved.pop(key, None)
        self.db.set_value.side_effect = set_value
        self.db.delete_value.side_effect = delete_value
        everyone = Mock(spec=discord.Role, id=1, permissions=SimpleNamespace(administrator=False))
        audience = Mock(spec=discord.Role, id=config.MEMBER_ROLE_ID, permissions=SimpleNamespace(administrator=False))
        management = Mock(spec=discord.Role, id=config.MANAGEMENT_ROLE_ID, permissions=SimpleNamespace(administrator=False))
        me = Mock(spec=discord.Member, id=10)
        roles = {r.id: r for r in (everyone, audience, management)}
        guild = Mock(id=5, default_role=everyone, me=me, get_role=lambda rid: roles.get(rid), get_member=lambda uid: me if uid == me.id else None)
        channel = Mock(id=H.CHANNEL_ID, guild=guild, overwrites={everyone: discord.PermissionOverwrite(send_messages=True, attach_files=False)},
                       permissions_for=lambda _: SimpleNamespace(manage_roles=True))
        channel.edit = AsyncMock()
        guild.fetch_channel = AsyncMock(return_value=channel)
        cog.target = Mock(return_value=channel)
        await cog.set_locked(True, 7)
        locked = channel.edit.call_args.kwargs['overwrites']
        self.assertFalse(locked[everyone].send_messages)
        self.assertFalse(locked[audience].send_messages)
        self.assertTrue(locked[management].send_messages)
        self.assertTrue(locked[me].send_messages)
        self.assertFalse(locked[everyone].attach_files)
        locked[everyone].embed_links = False
        channel.overwrites = locked
        await cog.set_locked(False, 7)
        restored = channel.edit.call_args.kwargs['overwrites']
        self.assertTrue(restored[everyone].send_messages)
        self.assertFalse(restored[everyone].attach_files)
        self.assertFalse(restored[everyone].embed_links)
        self.assertNotIn(audience, restored)
        self.assertNotIn(H.LOCK_KEY, saved)


class AccessTests(unittest.IsolatedAsyncioTestCase):
    async def test_clear_endpoint_requires_exact_confirmation_before_deleting(self):
        from aiohttp.test_utils import make_mocked_request
        from web.code_hunt import channel_action
        cog = Mock(clear_channel=AsyncMock(), channel_state=AsyncMock(return_value={}))
        request = make_mocked_request('POST', '/api/code-hunt/channel/clear')
        with patch('web.code_hunt._cog', return_value=cog), patch('web.api._actor', return_value=SimpleNamespace(id=7)), patch('web.api._body', AsyncMock(return_value={'confirmation': 'clear'})):
            response = await channel_action(request)
            self.assertEqual(response.status, 400)
            cog.clear_channel.assert_not_awaited()
        with patch('web.code_hunt._cog', return_value=cog), patch('web.api._actor', return_value=SimpleNamespace(id=7)), patch('web.api._body', AsyncMock(return_value={'confirmation': 'CLEAR'})):
            response = await channel_action(request)
            self.assertEqual(response.status, 200)
            cog.clear_channel.assert_awaited_once_with(7)

    async def check_access(self, user_id, level, can_manage=False, path='/api/code-hunt', method='GET'):
        from aiohttp import web
        from aiohttp.test_utils import make_mocked_request
        from cogs.dashboard import Dashboard
        bot = Mock()
        app = web.Application()
        app['bot'] = bot
        request = make_mocked_request(method, path, app=app)
        handler = AsyncMock(return_value=web.json_response({'secret': 'answer'}))
        with patch('cogs.dashboard._direct', return_value=True), patch('web.auth.session_user_id', AsyncMock(return_value=user_id)), patch('web.auth.access', AsyncMock(return_value=(level, []))), patch('web.auth.can_manage_code_hunt', AsyncMock(return_value=can_manage)):
            response = await Dashboard(bot).middleware(request, handler)
        return response, handler

    async def test_anonymous_users_cannot_read_codes_or_hiding_places(self):
        response, handler = await self.check_access(None, None)
        self.assertEqual(response.status, 401)
        handler.assert_not_awaited()

    async def test_helpers_cannot_read_codes_or_hiding_places(self):
        response, handler = await self.check_access(7, 'helper')
        self.assertEqual(response.status, 403)
        handler.assert_not_awaited()

    async def test_members_and_helpers_cannot_read_or_change_any_hunt_endpoint(self):
        from web.code_hunt import PATHS
        for level in ('member', 'helper'):
            for path in PATHS:
                for method in ('GET', 'POST', 'PUT'):
                    with self.subTest(level=level, path=path, method=method):
                        response, handler = await self.check_access(7, level, path=path, method=method)
                        self.assertEqual(response.status, 403)
                        handler.assert_not_awaited()

    async def test_management_can_access_all_hunt_endpoints(self):
        from web.code_hunt import PATHS
        for path in PATHS:
            response, handler = await self.check_access(7, 'member', can_manage=True, path=path)
            self.assertEqual(response.status, 200)
            handler.assert_awaited_once()

    async def test_management_does_not_get_general_admin_access(self):
        for path in ('/api/settings', '/api/discord/roles', '/api/tickets', '/api/code-hunt/not-authorized'):
            response, handler = await self.check_access(7, 'member', can_manage=True, path=path)
            self.assertEqual(response.status, 403)
            handler.assert_not_awaited()

    async def test_admin_can_access_hunt(self):
        response, handler = await self.check_access(7, 'admin', can_manage=True)
        self.assertEqual(response.status, 200)
        handler.assert_awaited_once()

    async def test_live_management_role_is_required_even_with_cached_admin_access(self):
        import discord
        import config
        from web.auth import can_manage_code_hunt
        member = Mock(spec=discord.Member, bot=False, guild_permissions=SimpleNamespace(administrator=False))
        member.get_role.side_effect = lambda role_id: object() if role_id == config.MANAGEMENT_ROLE_ID else None
        guild = Mock(fetch_member=AsyncMock(return_value=member))
        with patch('web.auth.guild_of', return_value=guild):
            self.assertTrue(await can_manage_code_hunt(Mock(), 7))
            member.get_role.return_value = None
            member.get_role.side_effect = None
            self.assertFalse(await can_manage_code_hunt(Mock(), 7))
            member.guild_permissions.administrator = True
            self.assertTrue(await can_manage_code_hunt(Mock(), 7))




def setUpModule():
    import config
    roles = patch.multiple(config, GUILD_ID=5, MEMBER_ROLE_ID=10, MANAGEMENT_ROLE_ID=11, ADMIN_ROLE_ID=12)
    roles.start()
    unittest.addModuleCleanup(roles.stop)
    channels = patch.multiple(H, CHANNEL_ID=101, TEST_CHANNEL_ID=102)
    channels.start()
    unittest.addModuleCleanup(channels.stop)


if __name__ == '__main__':
    unittest.main()
