import unittest

from reply_routing import (
    is_fast_route_message,
    is_heavy_message,
    reply_timeout_seconds,
    reply_max_output_tokens,
    reply_timing_seconds,
    telegram_edit_interval_seconds,
    continuation_max_output_tokens,
    continuation_messages,
    has_visible_text,
    with_heavy_reply_instruction,
)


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

    def test_heavy_timing_extends_first_text_and_stall_budgets(self):
        timing = reply_timing_seconds(
            "حلّل هالفكرة بالتفصيل",
            normal_timeout_seconds=90,
            heavy_timeout_seconds=240,
            normal_first_text_timeout_seconds=20,
            heavy_first_text_timeout_seconds=60,
            normal_stall_timeout_seconds=25,
            heavy_stall_timeout_seconds=60,
        )
        self.assertEqual(timing, (240, 60, 60))

    def test_ordinary_timing_preserves_existing_defaults(self):
        timing = reply_timing_seconds(
            "مرحبا",
            normal_timeout_seconds=90,
            heavy_timeout_seconds=240,
            normal_first_text_timeout_seconds=20,
            heavy_first_text_timeout_seconds=60,
            normal_stall_timeout_seconds=25,
            heavy_stall_timeout_seconds=60,
        )
        self.assertEqual(timing, (90, None, None))

    def test_media_timing_preserves_existing_defaults(self):
        timing = reply_timing_seconds(
            "حلّل الصورة " * 40,
            media_items=[object()],
            normal_timeout_seconds=90,
            heavy_timeout_seconds=240,
            normal_first_text_timeout_seconds=20,
            heavy_first_text_timeout_seconds=60,
            normal_stall_timeout_seconds=25,
            heavy_stall_timeout_seconds=60,
        )
        self.assertEqual(timing, (90, None, None))

    def test_heavy_reply_output_is_capped(self):
        self.assertEqual(
            reply_max_output_tokens("حلّل هالفكرة", heavy_max_output_tokens=2048),
            2048,
        )
        self.assertIsNone(
            reply_max_output_tokens("مرحبا", heavy_max_output_tokens=2048)
        )
        self.assertIsNone(
            reply_max_output_tokens(
                "حلّل الصورة " * 40,
                media_items=[object()],
                heavy_max_output_tokens=2048,
            )
        )

    def test_heavy_instruction_appends_to_every_variant(self):
        result = with_heavy_reply_instruction({"gemini": "أ", "compact": "ب"})
        self.assertTrue(result["gemini"].startswith("أ"))
        self.assertTrue(result["compact"].startswith("ب"))
        self.assertIn("2500 حرف", result["gemini"])
        self.assertIn("2500 حرف", result["compact"])

    def test_empty_provider_answer_is_not_visible(self):
        self.assertFalse(has_visible_text(""))
        self.assertFalse(has_visible_text("  \n "))
        self.assertFalse(has_visible_text(None))
        self.assertTrue(has_visible_text(" جواب "))

    def test_continuation_messages_carry_partial_answer(self):
        history, prompt, media = continuation_messages(
            ([("user", "سابق")], "حلّل كذا", None), "بداية الجواب"
        )
        self.assertEqual(history[-2:], [("user", "حلّل كذا"), ("assistant", "بداية الجواب")])
        self.assertIn("أكمل الجواب السابق", prompt)
        self.assertIn("800 حرف", prompt)
        self.assertIsNone(media)

    def test_continuation_is_a_small_wrap_up(self):
        self.assertEqual(continuation_max_output_tokens(1024), 384)
        self.assertEqual(continuation_max_output_tokens(256), 256)
        self.assertIsNone(continuation_max_output_tokens(None))

    def test_telegram_edit_pacing_eases_off(self):
        self.assertEqual(telegram_edit_interval_seconds(0), 1.0)
        self.assertEqual(telegram_edit_interval_seconds(29), 1.0)
        self.assertEqual(telegram_edit_interval_seconds(30), 3.0)
        self.assertEqual(telegram_edit_interval_seconds(119), 3.0)
        self.assertEqual(telegram_edit_interval_seconds(120), 5.0)

    def test_disabled_fast_route_still_uses_280_heavy_threshold(self):
        self.assertFalse(is_heavy_message("أ" * 280, max_chars=0))
        self.assertTrue(is_heavy_message("أ" * 281, max_chars=0))
        self.assertEqual(timeout("أ" * 281, max_chars=0), 240)


if __name__ == "__main__":
    unittest.main()
