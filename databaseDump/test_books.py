import json
import tempfile
import unittest
from pathlib import Path

from books import ItemRefs, attach_book_entries, build_records, load_books

ITEMS = [
    {"key": "mod:plain"},
    {"key": "mod:meta:1"},
    {"key": "mod:meta:2"},
    {"key": "mod:wand~a", "rawKey": "mod:wand", "nbt": "{color1:0,color2:1}"},
    {"key": "mod:wand~b", "rawKey": "mod:wand", "nbt": "{color1:0,color2:2}"},
    {"key": "mod:vial~a", "rawKey": "mod:vial", "nbt": '{brew:"speed"}'},
]


def books():
    return [{
        "id": "botania", "item": {"key": "mod:plain"}, "name": "书",
        "entries": [
            {"key": "a", "icon": {"key": "mod:meta:2"},
             "displayItems": [{"key": "mod:wand", "nbt": "{color2:2,color1:0}"}, {"key": "mod:vial"}],
             "pages": [{"type": "craftingRecipe", "items": [{"key": "mod:meta:32767"}, {"key": "mod:gone"}]},
                       {"type": "multiblock", "materials": [{"key": "mod:plain", "amount": 4}],
                        "structure": [{"x": 0, "y": 0, "z": 0, "block": "mod:plain"}]}]},
            {"key": "b", "linkedItems": [{"key": "mod:meta:32767"}, {"key": "mod:vial"}, {"key": "mod:wand"}]},
        ],
    }]


class BooksTest(unittest.TestCase):
    def test_references_resolve_against_the_item_table(self):
        refs = ItemRefs(ITEMS)
        # NBT 按内容比较，不看字段顺序
        self.assertEqual(refs.resolve({"key": "mod:wand", "nbt": "{color2:2,color1:0}"}), ["mod:wand~b"])
        # 只有一个变体时不带 NBT 的引用指向它，多个变体时不猜
        self.assertEqual(refs.resolve({"key": "mod:vial"}), ["mod:vial~a"])
        self.assertEqual(refs.resolve({"key": "mod:wand"}), [])
        self.assertEqual(refs.resolve({"key": "mod:meta:32767"}), ["mod:meta:1", "mod:meta:2"])
        self.assertEqual(refs.unresolved, {("mod:wand", "")})

    def test_records_hold_keys(self):
        book_records, entry_records = build_records(books(), ItemRefs(ITEMS))
        self.assertEqual(book_records, [{"id": "botania", "item": "mod:plain", "name": "书",
                                         "mod": "mod", "format": "botania", "entryCount": 2}])
        first = entry_records["botania"][0]
        self.assertEqual((first["book"], first["order"], first["icon"]), ("botania", 0, "mod:meta:2"))
        self.assertEqual(first["displayItems"], ["mod:wand~b", "mod:vial~a"])
        # 页面保留查不到的原 key
        self.assertEqual(first["pages"][0]["items"], ["mod:meta:1", "mod:meta:2", "mod:gone"])
        self.assertEqual(first["pages"][1]["materials"], [{"key": "mod:plain", "amount": 4}])
        self.assertEqual(first["pages"][1]["structure"][0]["block"], "mod:plain")

    def test_items_get_entries_from_display_and_linked_items(self):
        items = [dict(item) for item in ITEMS]
        items[0]["bookEntries"] = ["old:entry"]
        count, unresolved = attach_book_entries(items, books())
        links = {item["key"]: item.get("bookEntries") for item in items}
        self.assertEqual(count, 4)
        # 图标与页内材料不算关联
        self.assertIsNone(links["mod:plain"])
        self.assertEqual(links["mod:meta:1"], ["botania:b"])
        self.assertEqual(links["mod:meta:2"], ["botania:b"])
        self.assertEqual(links["mod:wand~b"], ["botania:a"])
        self.assertEqual(links["mod:vial~a"], ["botania:a", "botania:b"])
        self.assertEqual(unresolved, [("mod:wand", "")])

    def test_computronics_pages_join_the_manual(self):
        manual = {"id": "opencomputers", "item": {"key": "mod:plain"}, "categories": [{"key": "block"}],
                  "entries": [{"key": "block/a.md", "category": "block"}]}
        addon = {"id": "computronics", "item": {"key": "mod:plain"}, "categories": [{"key": "block"}],
                 "entries": [{"key": "block/a.md", "category": "block", "redirect": "block/b.md"}]}
        with tempfile.TemporaryDirectory() as directory:
            Path(directory, "opencomputers.json").write_text(json.dumps({"books": [manual, addon]}), "utf-8")
            merged, = load_books(directory)
        self.assertEqual([category["key"] for category in merged["categories"]], ["block", "computronics/block"])
        self.assertEqual(merged["entries"][1],
                         {"key": "computronics/block/a.md", "category": "computronics/block",
                          "redirect": "computronics/block/b.md"})
        records, entries = build_records([merged], ItemRefs(ITEMS))
        self.assertEqual((records[0]["entryCount"], entries["opencomputers"][1]["order"]), (2, 1))

    def test_load_skips_the_report(self):
        with tempfile.TemporaryDirectory() as directory:
            Path(directory, "a.json").write_text(json.dumps({"books": [{"id": "x", "entries": []}]}), "utf-8")
            Path(directory, "report.json").write_text('{"books": {"x": {}}}', "utf-8")
            self.assertEqual([book["id"] for book in load_books(directory)], ["x"])


if __name__ == "__main__":
    unittest.main()
