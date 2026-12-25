import unittest

from quests import attach_item_keys, resolve_stack_keys


class QuestItemKeysTest(unittest.TestCase):
    def record(self):
        return {
            "questID": "AAAAAAAAAAAAAAAAAAADjA",
            "properties": {"betterquesting": {"icon": {"id": "TwilightForest:item.lampOfCinders", "Damage": 0}}},
            "tasks": [{"index": 0, "requiredItems": [{"id": "TwilightForest:item.lampOfCinders", "Damage": 0}]}],
            "rewards": [
                {"index": 0, "rewards": [{"id": "TConstruct:cleaver", "Damage": 0,
                                          "tag": {"display": {"Name": "Paper Cleaver"}}}]},
                {"index": 1, "choices": [{"id": "minecraft:paper", "Damage": 4, "tag": {"x": 1}},
                                         {"id": "minecraft:stone", "Damage": 0}]},
            ],
        }

    def test_only_nbt_variants_get_keys(self):
        record = self.record()
        keys = {"AAAAAAAAAAAAAAAAAAADjA": {
            "icon": "TwilightForest:item.lampOfCinders",
            "tasks": {"0": ["TwilightForest:item.lampOfCinders"]},
            "rewards": {"0": ["TConstruct:cleaver_abc"], "1": ["minecraft:paper:4_def", "minecraft:stone"]},
        }}
        self.assertEqual(attach_item_keys(record, keys), 2)
        self.assertEqual(record["rewards"][0]["rewards"][0]["key"], "TConstruct:cleaver_abc")
        self.assertEqual(record["rewards"][1]["choices"][0]["key"], "minecraft:paper:4_def")
        self.assertNotIn("key", record["rewards"][1]["choices"][1])
        self.assertNotIn("key", record["properties"]["betterquesting"]["icon"])

    def test_missing_quest_is_untouched(self):
        record = self.record()
        self.assertEqual(attach_item_keys(record, {}), 0)


class ResolveStackKeysTest(unittest.TestCase):
    def test_keys_the_item_table_rewrote(self):
        stacks = [{"id": "chisel:chisel", "Damage": 32767},
                  {"id": "ifu:kit", "Damage": 32767},
                  {"id": "minecraft:stone", "Damage": 1},
                  {"id": "gs:plate", "Damage": 100, "key": "gs:plate:100_gLuB0gegBqh1aRe"},
                  {"id": "aspectrecipeindex:aspect", "Damage": 0, "key": "aspectrecipeindex:aspect_abc"},
                  {"id": "missing:item", "Damage": 32767}]
        record = {"tasks": [{"index": 0, "requiredItems": stacks}]}
        published = {"chisel:chisel", "ifu:kit:10", "ifu:kit:2", "minecraft:stone:1", "gs:plate:100",
                     "aspectrecipeindex:aspect_Aer"}
        renamed = {"aspectrecipeindex:aspect_abc": "aspectrecipeindex:aspect_Aer"}
        self.assertEqual(resolve_stack_keys(record, published, renamed), 4)
        self.assertEqual([stack.get("key") for stack in stacks],
                         ["chisel:chisel", "ifu:kit:2", None, "gs:plate:100",
                          "aspectrecipeindex:aspect_Aer", None])

    def test_wildcard_of_an_item_with_only_nbt_variants(self):
        record = {"tasks": [{"index": 0, "requiredItems": [{"id": "Botania:twigWand", "Damage": 32767}]}]}
        published = {"Botania:twigWand_b": "Botania:twigWand", "Botania:twigWand_a": "Botania:twigWand"}
        self.assertEqual(resolve_stack_keys(record, published), 1)
        self.assertEqual(record["tasks"][0]["requiredItems"][0]["key"], "Botania:twigWand_a")


if __name__ == "__main__":
    unittest.main()
