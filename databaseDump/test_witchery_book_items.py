import unittest

from witchery_book_items import link_witchery_items

ITEMS = [
    {"key": "minecraft:cactus", "translatedName": "仙人掌"},
    {"key": "witchery:cactus", "translatedName": "仙人掌"},
    {"key": "chisel:cobblestone:1", "translatedName": "圆石"},
    {"key": "witchery:arthana:249", "translatedName": "仪祭匕首"},
    {"key": "witchery:arthana", "translatedName": "仪祭匕首"},
    {"key": "witchery:ingredient:21", "translatedName": "颠茄花"},
    {"key": "witchery:belladonna", "translatedName": "颠茄"},
    {"key": "witchery:seedsbelladonna", "translatedName": "颠茄种子"},
    {"key": "witchery:mysticbranch", "translatedName": "神秘枝条"},
    {"key": "witchery:witchsapling", "translatedName": "山梨树树苗"},
    {"key": "witchery:ingredient:31", "translatedName": "角魔之息"},
]


def keys(entry):
    return [ref["key"] for ref in entry.get("linkedItems", [])]


class WitcheryBookItemsTest(unittest.TestCase):
    def test_names_in_the_text_become_linked_items(self):
        books = [{"id": "witchery.rites", "entries": [
            {"key": "1", "pages": [{"type": "rite", "text": ""}]},
            {"key": "2", "displayItems": [{"key": "witchery:ingredient:21"}], "pages": [{"type": "rite", "text":
                "§n仪式§r\n\n§8>§0 仙人掌\n§8>§0 圆石\n§8>§0 仪祭匕首（可选）\n§8>§0 颠茄花\n\n§8祭坛之力§0 500\n"}]},
        ]}]
        link_witchery_items(books, ITEMS)
        # 原版优先；只认原版与巫术；同一注册名取基本型；已在 displayItems 的不重复
        self.assertEqual(keys(books[0]["entries"][1]), ["minecraft:cactus", "witchery:arthana"])
        self.assertEqual(link_witchery_items(books, ITEMS), 0)

    def test_plant_pages_oven_table_and_intro_tools(self):
        books = [
            {"id": "witchery.herbology", "entries": [{"key": "2", "pages": [{"type": "plant", "text": "§n颠茄§r"}]}]},
            {"id": "witchery.oven", "entries": [{"key": "3", "pages": [{"type": "text", "text": "山梨 §8角魔之息§0"}]}]},
            {"id": "witchery.wands", "entries": [{"key": "1", "pages": [{"type": "text", "text": ""}]}]},
            {"id": "witchery.vampirebook", "entries": [{"key": "toc", "pages": [{"text": "§8仙人掌§0"}]}]},
            {"id": "botania", "entries": [{"key": "a", "pages": [{"text": "§8仙人掌§0"}]}]},
        ]
        link_witchery_items(books, ITEMS)
        self.assertEqual(keys(books[0]["entries"][0]),
                         ["witchery:belladonna", "witchery:seedsbelladonna", "witchery:ingredient:21"])
        self.assertEqual(keys(books[1]["entries"][0]), ["witchery:ingredient:31", "witchery:witchsapling"])
        self.assertEqual(keys(books[2]["entries"][0]), ["witchery:mysticbranch"])
        self.assertEqual([keys(book["entries"][0]) for book in books[3:]], [[], []])


if __name__ == "__main__":
    unittest.main()
