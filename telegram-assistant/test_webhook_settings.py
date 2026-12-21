import hashlib
import unittest

from webhook_settings import resolve_webhook_settings


class WebhookSettingsTests(unittest.TestCase):
    def test_direct_render_behaviour_is_unchanged_without_new_env(self):
        settings = resolve_webhook_settings(
            render_external_url="https://assistant.example/",
            public_webhook_url=None,
            webhook_secret=None,
            bot_token="test-token",
        )
        expected = hashlib.sha256(b"test-token").hexdigest()
        self.assertEqual(settings.url_path, expected)
        self.assertEqual(settings.secret_token, expected)
        self.assertEqual(
            settings.webhook_url, f"https://assistant.example/{expected}"
        )
        self.assertFalse(settings.public_front_door)

    def test_public_front_door_uses_independent_secret(self):
        settings = resolve_webhook_settings(
            render_external_url="https://assistant.example",
            public_webhook_url="https://front.example/assistant/",
            webhook_secret="independent_secret-123",
            bot_token="test-token",
        )
        self.assertEqual(settings.url_path, "independent_secret-123")
        self.assertEqual(settings.secret_token, "independent_secret-123")
        self.assertEqual(settings.webhook_url, "https://front.example/assistant")
        self.assertTrue(settings.public_front_door)

    def test_public_front_door_requires_secret(self):
        with self.assertRaisesRegex(ValueError, "WEBHOOK_SECRET is required"):
            resolve_webhook_settings(
                render_external_url="https://assistant.example",
                public_webhook_url="https://front.example/assistant",
                webhook_secret="",
                bot_token="test-token",
            )

    def test_public_front_door_requires_https(self):
        with self.assertRaisesRegex(ValueError, "must start with https"):
            resolve_webhook_settings(
                render_external_url="https://assistant.example",
                public_webhook_url="http://front.example/assistant",
                webhook_secret="independent_secret-123",
                bot_token="test-token",
            )

    def test_invalid_secret_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "WEBHOOK_SECRET must be"):
            resolve_webhook_settings(
                render_external_url="https://assistant.example",
                public_webhook_url=None,
                webhook_secret="too short!",
                bot_token="test-token",
            )


if __name__ == "__main__":
    unittest.main()
