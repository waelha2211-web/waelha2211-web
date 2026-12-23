import unittest

from reply_routing import is_fast_route_message, is_heavy_message, reply_timeout_seconds


def timeout(prompt, media_items=None, normal=90, heavy=240, max_chars=280):
    return reply_timeout_seconds(
        prompt,
        media_items,
        normal_timeout_seconds=normal,
        heavy_timeout_seconds=heavy,
        max_chars=max_chars,
    )


class ReplyRoutingTests(unittest.TestCase):
    def test_short_message_keeps_normal_timeout(self):
        self.assertEqual(timeout("مرحبا، كيفك اليوم؟"), 90)
        self.assertTrue(is_fast_route_message("مرحبا، كيفك اليوم؟"))
        self.assertFalse(is_heavy_message("مرحبا، كيفك اليوم؟"))

    def test_long_message_gets_heavy_timeout(self):
        prompt = "اشرح لي الموضوع بالتفصيل " * 20
        self.assertGreater(len(prompt), 280)
        self.assertTrue(is_heavy_message(prompt))
        self.assertEqual(timeout(prompt), 240)

    def test_heavy_marker_gets_heavy_timeout_even_when_short(self):
        self.assertTrue(is_heavy_message("حلّل هالفكرة"))
        self.assertEqual(timeout("حلّل هالفكرة"), 240)

    def test_media_keeps_normal_timeout(self):
        prompt = "حلّل الصورة " * 40
        self.assertEqual(timeout(prompt, media_items=[object()]), 90)

    def test_heavy_timeout_never_shortens_a_longer_normal_timeout(self):
        self.assertEqual(timeout("حلّل هالفكرة", normal=300, heavy=240), 300)

    def test_disabled_fast_route_still_uses_280_heavy_threshold(self):
        self.assertFalse(is_heavy_message("أ" * 280, max_chars=0))
        self.assertTrue(is_heavy_message("أ" * 281, max_chars=0))
        self.assertEqual(timeout("أ" * 281, max_chars=0), 240)


if __name__ == "__main__":
    unittest.main()
