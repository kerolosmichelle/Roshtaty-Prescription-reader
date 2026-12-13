"""اختبارات تحليل رد البوت. شغل: python test_rxparse.py"""

import unittest

from rxparse import parse_reply

GOOD = (
    'RX_BEGIN\n{"medicines":[{"name":"Augmentin","strength":"1g","form":"tab",'
    '"dose":"1","frequency":"2x","duration":"7d"},{"name":"Panadol"}],'
    '"unclear":["اسم التالت"],"notes":"ملاحظة"}\nRX_END'
)


class ParseTests(unittest.TestCase):
    def test_reads_a_clean_answer(self):
        result = parse_reply(GOOD)
        self.assertTrue(result["ok"])
        self.assertIsNone(result["error"])
        self.assertEqual(len(result["medicines"]), 2)
        self.assertEqual(result["medicines"][0], {
            "name": "Augmentin", "strength": "1g", "form": "tab",
            "dose": "1", "frequency": "2x", "duration": "7d",
        })
        self.assertEqual(result["medicines"][1]["name"], "Panadol")
        self.assertEqual(result["medicines"][1]["dose"], "")
        self.assertEqual(result["unclear"], ["اسم التالت"])
        self.assertEqual(result["notes"], "ملاحظة")

    def test_ignores_text_around_the_block(self):
        result = parse_reply("أهلا، دي القراية:\n\n" + GOOD + "\n\nلو فيه حاجة غلط قولي.")
        self.assertTrue(result["ok"])
        self.assertEqual(result["medicines"][0]["name"], "Augmentin")

    def test_accepts_a_code_fence(self):
        fenced = "RX_BEGIN\n```json\n{\"medicines\":[{\"name\":\"X\"}],\"unclear\":[],\"notes\":\"\"}\n```\nRX_END"
        result = parse_reply(fenced)
        self.assertTrue(result["ok"], result["error"])
        self.assertEqual(result["medicines"][0]["name"], "X")

    def test_accepts_bold_markers_and_invisible_characters(self):
        text = "**RX_BEGIN**\n{\"medicines\":[],\"unclear\":[],\"notes\":\"تمام\"}\n**RX_END**"
        self.assertTrue(parse_reply(text)["ok"])
        text2 = "\u200fRX_BEGIN\u200f\n{\"medicines\":[],\"unclear\":[],\"notes\":\"\"}\nRX_END\u200f"
        self.assertTrue(parse_reply(text2)["ok"])

    def test_repairs_a_trailing_comma(self):
        text = "RX_BEGIN\n{\"medicines\":[{\"name\":\"X\",}],\"unclear\":[],\"notes\":\"\"}\nRX_END"
        result = parse_reply(text)
        self.assertTrue(result["ok"], result["error"])
        self.assertEqual(result["medicines"][0]["name"], "X")

    def test_missing_markers_falls_back_to_raw(self):
        plain = "معلش، الصورة مش واضحة. جرب تاني."
        result = parse_reply(plain)
        self.assertFalse(result["ok"])
        self.assertEqual(result["raw"], plain)
        self.assertEqual(result["medicines"], [])
        self.assertIn("RX_BEGIN", result["error"])

    def test_broken_json_falls_back_to_raw(self):
        text = "RX_BEGIN\n{\"medicines\":[ oops }\nRX_END"
        result = parse_reply(text)
        self.assertFalse(result["ok"])
        self.assertEqual(result["raw"], text)

    def test_empty_block_falls_back(self):
        self.assertFalse(parse_reply("RX_BEGIN\n\nRX_END")["ok"])

    def test_json_that_is_not_an_object_falls_back(self):
        self.assertFalse(parse_reply("RX_BEGIN\n[1,2,3]\nRX_END")["ok"])

    def test_missing_keys_are_tolerated(self):
        result = parse_reply("RX_BEGIN\n{\"notes\":\"بس كده\"}\nRX_END")
        self.assertTrue(result["ok"])
        self.assertEqual(result["medicines"], [])
        self.assertEqual(result["notes"], "بس كده")

    def test_unclear_items_of_any_shape_become_text(self):
        text = ('RX_BEGIN\n{"medicines":[],"unclear":[{"name":"حاجة","why":"مش واضح"},"حاجة تانية"],'
                '"notes":""}\nRX_END')
        result = parse_reply(text)
        self.assertTrue(result["ok"])
        self.assertEqual(result["unclear"], ["حاجة - مش واضح", "حاجة تانية"])

    def test_empty_rows_are_dropped(self):
        text = ('RX_BEGIN\n{"medicines":[{"name":"","strength":""},{"name":"X"}],'
                '"unclear":[],"notes":""}\nRX_END')
        result = parse_reply(text)
        self.assertEqual(len(result["medicines"]), 1)

    def test_never_raises_on_weird_input(self):
        for value in (None, 123, "", b"bytes", {"a": 1}):
            result = parse_reply(value)
            self.assertIn("ok", result)
            self.assertFalse(result["ok"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
