import gzip
import json
import tempfile
import unittest
from pathlib import Path

from quests import build_records


def packed_book():
    """2.9.3 起的单文件任务书：根字段带 NBT 类型后缀，列表是“序号:类型”的对象。"""
    def quest(low, name, prerequisite=None):
        record = {
            "questIDHigh:4": 0,
            "questIDLow:4": low,
            "preRequisites:9": {},
            "properties:10": {"betterquesting:10": {"name:8": name, "desc:8": "d" + name}},
            "rewards:9": {},
            "tasks:9": {},
        }
        if prerequisite is not None:
            record["preRequisites:9"] = {"0:10": {"questIDHigh:4": 0, "questIDLow:4": prerequisite}}
        return record

    def line(low, order, quests):
        return {
            "questLineIDHigh:4": 0,
            "questLineIDLow:4": low,
            "order:3": order,
            "properties:10": {"betterquesting:10": {"name:8": f"L{low}", "desc:8": ""}},
            "quests:9": {f"{i}:10": {"questIDHigh:4": 0, "questIDLow:4": q, "x:3": i, "y:3": 0}
                         for i, q in enumerate(quests)},
        }

    return {
        "format:8": "3.1.0",
        "questSettings:10": {},
        "questDatabase:9": {"0:10": quest(1, "A"), "1:10": quest(2, "B", prerequisite=1)},
        # 任务线故意按 order 倒着放，输出必须按 order 排。
        "questLines:9": {"0:10": line(7, 1, [2]), "1:10": line(6, 0, [1, 2])},
    }


class PackedQuestBookTest(unittest.TestCase):
    def build(self, book, translations=None):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "DefaultQuests.json.gz"
            with gzip.open(path, "wt", encoding="utf-8") as handle:
                json.dump(book, handle)
            return build_records(path, translations or {})

    def test_records_match_the_folder_shape(self):
        lines, quests, missing, warnings = self.build(packed_book())
        self.assertEqual(len(quests), 2)
        self.assertEqual(warnings, [])
        self.assertEqual(len(missing), 4 + 4)  # 2 个任务 + 2 条任务线，各缺 name 与 desc 的译文
        self.assertEqual([record["order"] for record in lines], [0, 1])
        self.assertEqual(lines[0]["properties"]["betterquesting"]["originalName"], "L6")
        self.assertEqual([p["x"] for p in lines[0]["quests"]], [0, 1])
        self.assertEqual(quests[0]["preRequisites"] + quests[1]["preRequisites"],
                         [{"questID": quests[0]["questID"]}])

    def test_translation_replaces_text(self):
        qid = self.build(packed_book())[1][0]["questID"]
        _, quests, _, _ = self.build(packed_book(), {f"betterquesting.quest.{qid}.name": "甲"})
        self.assertEqual(next(q for q in quests if q["questID"] == qid)["properties"]["betterquesting"]["name"], "甲")

    def test_order_gap_is_rejected(self):
        book = packed_book()
        book["questLines:9"]["0:10"]["order:3"] = 5
        with self.assertRaises(ValueError):
            self.build(book)

    def test_missing_sections_are_rejected(self):
        with self.assertRaises(ValueError):
            self.build({"format:8": "3.1.0"})


if __name__ == "__main__":
    unittest.main()
