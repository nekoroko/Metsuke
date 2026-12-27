# tests/test_rewrite.py — 書き直した回答に、撤回のいきさつを残さない
#
# 2026-12-27 の実行で、最終回答に「※先の回答で記載した…は撤回します」が残り、
# 取り下げた数字と日付を数値の照合がもう一度指摘した。

import datetime
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from stubs import install_llm_stubs  # noqa: E402

install_llm_stubs()

import graph  # noqa: E402
import numeric as n  # noqa: E402
from parsing import extract_done, strip_retractions  # noqa: E402
from state import make_initial_state  # noqa: E402

BODY = "## 日経平均株価\n\n- 値: **60,245.04**（前日比 -370.35、-0.61%）[種別不明]（時点は未確認です。）"
RETRACTION = (
    "※先の回答で記載した「2026年12月25日終値」「年初来高値72,831.73円」「年初来安値50,558.91円」等は、"
    "実際の検索結果・出典に見当たらなかったため撤回します。また「今日（2026年12月27日）が土曜日」という"
    "曜日の記載も誤りであり撤回します（2026年12月27日の実際の曜日は未確認）。"
)
SUMMARY = "**まとめ:** 時点を含む最新値は確定できませんでした。"
ANSWER = f"{BODY}\n\n{RETRACTION}\n\n{SUMMARY}"


class TestStripRetractions(unittest.TestCase):
    def test_measured_case(self):
        self.assertEqual(strip_retractions(ANSWER), f"{BODY}\n\n{SUMMARY}")

    def test_keeps_the_rest_of_the_line(self):
        self.assertEqual(
            strip_retractions("前回の回答の金額は訂正しました。正しい合計は50,110円です。"),
            "正しい合計は50,110円です。")

    def test_reported_facts_are_kept(self):
        for text in ("政府は法案を撤回しました。", "同社は業績予想を修正しました。誤りでした。",
                     "前回の報告より売上は増えました。", "A\n\n\n\nB"):
            with self.subTest(text=text):
                self.assertEqual(strip_retractions(text), text)

    def test_never_empties_the_answer(self):
        self.assertEqual(strip_retractions(RETRACTION), RETRACTION)


class TestCorrectStep(unittest.TestCase):
    def _run(self, history):
        state = make_initial_state("日経平均を調べて")
        state["history"] = history
        return graph.correct_step(state)

    def test_rewritten_answer_is_cleaned_before_checking(self):
        source = {"role": "result", "origin": n.ORIGIN_SOURCE,
                  "content": "日経平均株価 60,245.04 前日比 -370.35 -0.61%"}
        out = self._run([source, {"role": "assistant", "content": "DONE: 年初来高値72,831.73円"},
                         {"role": "assistant", "content": f"THOUGHT: 直す\nDONE: {ANSWER}"}])
        final = [h for h in out["history"] if h["role"] == "assistant"][-1]["content"]
        self.assertNotIn("撤回", final)
        self.assertNotIn("72,831.73", final)
        self.assertTrue(final.startswith("THOUGHT: 直す"))
        issues = "\n".join(out["numeric_result"]["issues"])
        self.assertNotIn("72,831.73円", issues)
        self.assertNotIn("日曜日", issues)

    def test_first_answer_is_untouched(self):
        out = self._run([{"role": "assistant", "content": f"DONE: {ANSWER}"}])
        self.assertEqual(extract_done(out["history"][:1]), ANSWER)


class TestToday(unittest.TestCase):
    def test_weekday_is_given(self):
        self.assertEqual(n.today_label(datetime.datetime(2026, 12, 27)), "2026年12月27日（日曜日）")


if __name__ == "__main__":
    unittest.main()
