import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

import discord

from constants.celestial_constants import CELESTIAL_TEXT_CHANNELS
from utils.functions.giveaway_role_handler import (
    giveaway_role_add_handler,
    giveaway_role_remove_handler,
    send_ga_info_dm,
)
from utils.functions.market_alert_role_handler import (
    market_alert_role_add_handler,
    market_alert_role_remove_handler,
)


def forbidden_dm():
    response = SimpleNamespace(status=403, reason="Forbidden")
    return discord.Forbidden(
        response,
        {
            "code": 50278,
            "message": "Cannot send messages to this user due to having no mutual guilds",
        },
    )


class GiveawayNotificationTests(unittest.IsolatedAsyncioTestCase):
    async def test_successful_dm_does_not_fetch_fallback(self):
        member = SimpleNamespace(send=AsyncMock())
        embed = discord.Embed()
        with patch(
            "utils.functions.giveaway_role_handler.fetch_member_channel_id",
            new_callable=AsyncMock,
        ) as fetch:
            await send_ga_info_dm(Mock(), member, embed)

        member.send.assert_awaited_once_with(embed=embed)
        fetch.assert_not_awaited()

    async def test_forbidden_dm_uses_personal_channel(self):
        bot = Mock()
        channel = SimpleNamespace(send=AsyncMock())
        member = SimpleNamespace(
            id=123,
            display_name="Member",
            mention="<@123>",
            send=AsyncMock(side_effect=forbidden_dm()),
            guild=SimpleNamespace(get_channel=Mock(return_value=channel)),
        )
        embed = discord.Embed()
        with patch(
            "utils.functions.giveaway_role_handler.fetch_member_channel_id",
            new_callable=AsyncMock,
            return_value=456,
        ) as fetch, patch("utils.functions.giveaway_role_handler.pretty_log"):
            await send_ga_info_dm(bot, member, embed)

        fetch.assert_awaited_once_with(bot, 123)
        member.guild.get_channel.assert_called_once_with(456)
        channel.send.assert_awaited_once_with(
            content="<@123>, I couldn't DM you the giveaway info, so I'm sending it here instead.",
            embed=embed,
        )

    async def test_forbidden_dm_uses_public_channel_when_no_personal_channel(self):
        bot = Mock()
        channel = SimpleNamespace(send=AsyncMock())
        member = SimpleNamespace(
            id=123,
            display_name="Member",
            mention="<@123>",
            send=AsyncMock(side_effect=forbidden_dm()),
            guild=SimpleNamespace(get_channel=Mock(return_value=channel)),
        )
        with patch(
            "utils.functions.giveaway_role_handler.fetch_member_channel_id",
            new_callable=AsyncMock,
            return_value=None,
        ), patch("utils.functions.giveaway_role_handler.pretty_log"):
            await send_ga_info_dm(bot, member, discord.Embed())

        member.guild.get_channel.assert_called_once_with(
            CELESTIAL_TEXT_CHANNELS.off_topic
        )
        channel.send.assert_awaited_once()

    async def test_extra_entry_role_changes_pass_bot_to_fallback(self):
        for handler in (giveaway_role_add_handler, giveaway_role_remove_handler):
            with self.subTest(handler=handler.__name__):
                bot = Mock()
                channel = SimpleNamespace(send=AsyncMock())
                member = SimpleNamespace(
                    id=123,
                    display_name="Member",
                    mention="<@123>",
                    send=AsyncMock(side_effect=forbidden_dm()),
                    guild=SimpleNamespace(get_channel=Mock(return_value=channel)),
                )
                role = SimpleNamespace(id=456, name="Role")
                with (
                    patch("utils.functions.giveaway_role_handler.BLACKLISTED_ROLES", set()),
                    patch("utils.functions.giveaway_role_handler.ALLOWED_JOIN_ROLES", set()),
                    patch("utils.functions.giveaway_role_handler.Extra_Entries", {456: 1}),
                    patch(
                        "utils.functions.giveaway_role_handler.fetch_all_user_ga_entries",
                        new_callable=AsyncMock,
                        return_value=[{"giveaway_id": 1, "entry_count": 2}],
                    ),
                    patch(
                        "utils.functions.giveaway_role_handler.fetch_giveaway_by_id",
                        new_callable=AsyncMock,
                        return_value={"message_id": 2, "channel_id": 3},
                    ),
                    patch(
                        "utils.functions.giveaway_role_handler.update_ga_entry",
                        new_callable=AsyncMock,
                    ) as update,
                    patch(
                        "utils.functions.giveaway_role_handler.design_embed",
                        side_effect=lambda embed, **kwargs: embed,
                    ),
                    patch(
                        "utils.functions.giveaway_role_handler.fetch_member_channel_id",
                        new_callable=AsyncMock,
                        return_value=789,
                    ) as fetch,
                    patch("utils.functions.giveaway_role_handler.pretty_log"),
                ):
                    await handler(bot, member, role)

                fetch.assert_awaited_once_with(bot, 123)
                expected_count = 3 if handler is giveaway_role_add_handler else 1
                update.assert_awaited_once_with(bot, 1, 123, expected_count)
                channel.send.assert_awaited_once()


class MarketAlertNotificationTests(unittest.IsolatedAsyncioTestCase):
    async def test_forbidden_add_dm_logs_reason_without_error_trace(self):
        member = SimpleNamespace(
            id=123,
            display_name="Member",
            display_avatar=SimpleNamespace(url="https://example.com/avatar.png"),
            send=AsyncMock(side_effect=forbidden_dm()),
        )
        role = SimpleNamespace(id=456, name="Role")
        with patch(
            "utils.cache.market_alert_cache.get_user_total_market_alerts_from_cache",
            return_value=2,
        ), patch(
            "utils.cache.market_alert_cache.determine_total_market_alerts_for_user",
            return_value=5,
        ), patch("utils.functions.market_alert_role_handler.pretty_log") as log:
            await market_alert_role_add_handler(Mock(), member, role)

        self.assertEqual(log.call_args.kwargs["tag"], "warn")
        self.assertIn("50278", log.call_args.kwargs["message"])

    async def test_forbidden_remove_dm_still_removes_excess_alerts(self):
        member = SimpleNamespace(
            id=123, display_name="Member", send=AsyncMock(side_effect=forbidden_dm())
        )
        role = SimpleNamespace(id=456, name="Role")
        with patch(
            "utils.cache.market_alert_cache.fetch_user_alerts_from_cache",
            return_value=[{}, {}],
        ), patch(
            "utils.cache.market_alert_cache.determine_total_market_alerts_for_user",
            return_value=1,
        ), patch(
            "utils.functions.market_alert_role_handler.remove_recent_market_alerts",
            new_callable=AsyncMock,
            return_value=[],
        ) as remove, patch("utils.functions.market_alert_role_handler.pretty_log") as log:
            bot = Mock()
            await market_alert_role_remove_handler(bot, member, role)

        remove.assert_awaited_once_with(bot, member, 1)
        self.assertEqual(log.call_args.kwargs["tag"], "warn")
        self.assertIn("50278", log.call_args.kwargs["message"])


if __name__ == "__main__":
    unittest.main()
