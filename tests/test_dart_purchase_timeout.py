import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from group_command_func.server_shop.buy import (
    BalloonPopView,
    processing_dart_purchase,
)


class DartPurchaseTimeoutTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        processing_dart_purchase.discard("Test Dart")

    async def asyncTearDown(self):
        processing_dart_purchase.discard("Test Dart")

    async def test_timeout_releases_pending_dart_and_updates_message(self):
        message = SimpleNamespace(edit=AsyncMock())
        view = BalloonPopView(
            balloon_options=[],
            bot=None,
            user=SimpleNamespace(id=1),
            dart_name="Test Dart",
            testing=False,
        )
        view.message = message
        processing_dart_purchase.add("Test Dart")

        with patch(
            "group_command_func.server_shop.buy.update_currency",
            new_callable=AsyncMock,
        ) as update_currency:
            await view.on_timeout()

        self.assertNotIn("Test Dart", processing_dart_purchase)
        message.edit.assert_awaited_once_with(
            content="Dart choice timed out. Please try again.",
            embed=None,
            view=None,
        )
        update_currency.assert_not_awaited()

    async def test_timeout_does_not_release_dart_after_choice_started(self):
        message = SimpleNamespace(edit=AsyncMock())
        view = BalloonPopView(
            balloon_options=[],
            bot=None,
            user=SimpleNamespace(id=1),
            dart_name="Test Dart",
            testing=False,
        )
        view.message = message
        view.choice_made = True
        processing_dart_purchase.add("Test Dart")

        await view.on_timeout()

        self.assertIn("Test Dart", processing_dart_purchase)
        message.edit.assert_not_awaited()


if __name__ == "__main__":
    unittest.main()
