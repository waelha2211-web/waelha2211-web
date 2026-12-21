import unittest

from webhook_settings import resolve_webhook_settings


class WebhookSettingsTests(unittest.TestCase):
    def test_legacy_direct_render_behaviour_is_unchanged_without_new_env(self):
        settings = resolve_webhook_settings(
            render_external_url="https://finance.example/",
            public_webhook_url=None,
            webhook_secret=None,
            bot_token="test-token",
        )
        self.assertEqual(settings.url_path, "test-token")
        self.assertIsNone(settings.secret_token)
        self.assertEqual(settings.webhook_url, "https://finance.example/test-token")
        self.assertFalse(settings.public_front_door)

    def test_secret_alone_moves_direct_webhook_off_the_bot_token(self):
        settings = resolve_webhook_settings(
            render_external_url="https://finance.example",
            public_webhook_url=None,
            webhook_secret="independent_secret-123",
            bot_token="test-token",
        )
        self.assertEqual(settings.url_path, "independent_secret-123")
        self.assertEqual(settings.secret_token, "independent_secret-123")
        self.assertEqual(
            settings.webhook_url, "https://finance.example/independent_secret-123"
        )
        self.assertFalse(settings.public_front_door)

    def test_public_front_door_uses_independent_secret(self):
        settings = resolve_webhook_settings(
            render_external_url="https://finance.example",
            public_webhook_url="https://front.example/expenses/",
            webhook_secret="independent_secret-123",
            bot_token="test-token",
        )
        self.assertEqual(settings.url_path, "independent_secret-123")
        self.assertEqual(settings.secret_token, "independent_secret-123")
        self.assertEqual(settings.webhook_url, "https://front.example/expenses")
        self.assertTrue(settings.public_front_door)

    def test_public_front_door_requires_secret(self):
        with self.assertRaisesRegex(ValueError, "WEBHOOK_SECRET is required"):
            resolve_webhook_settings(
                render_external_url="https://finance.example",
                public_webhook_url="https://front.example/expenses",
                webhook_secret=None,
                bot_token="test-token",
            )

    def test_public_front_door_requires_https(self):
        with self.assertRaisesRegex(ValueError, "must start with https"):
            resolve_webhook_settings(
                render_external_url="https://finance.example",
                public_webhook_url="http://front.example/expenses",
                webhook_secret="independent_secret-123",
                bot_token="test-token",
            )

    def test_invalid_secret_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "WEBHOOK_SECRET must be"):
            resolve_webhook_settings(
                render_external_url="https://finance.example",
                public_webhook_url=None,
                webhook_secret="has a space and @",
                bot_token="test-token",
            )


if __name__ == "__main__":
    unittest.main()
