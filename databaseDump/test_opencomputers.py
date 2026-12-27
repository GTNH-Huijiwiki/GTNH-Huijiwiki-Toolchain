import unittest

import opencomputers
from books import ItemRefs


def export(**overrides):
    data = {
        "format": 1,
        "methods": {"a.B#get": {"doc": "function()", "docHash": "d1", "codeHash": "c1"}},
        "components": [{"name": "thing", "class": "a.B", "kind": "block", "methods": {"get": "a.B#get"},
                        "providers": [{"key": "mod:block"}, {"key": "mod:gone:3"}]}],
        "values": [],
        "problems": [{"type": "uncovered"}],
    }
    data.update(overrides)
    return data


class BuildRecords(unittest.TestCase):
    def test_methods_get_ids_and_providers_become_item_keys(self):
        refs = ItemRefs([{"key": "mod:block"}])
        methods, components, values = opencomputers.build_records(export(), refs)
        self.assertEqual("a.B#get", methods[0]["id"])
        self.assertEqual(["mod:block", "mod:gone:3"], components[0]["providers"])
        self.assertEqual({("mod:gone:3", "")}, refs.unresolved)
        self.assertEqual([], values)

    def test_unmatched_nbt_variant_falls_back_to_the_item(self):
        refs = ItemRefs([{"key": "OC:item:5"}])
        self.assertEqual(["OC:item:5"], opencomputers.provider_keys(
            {"key": "OC:item:5", "nbt": "{oc:unmanaged:1b}"}, refs))
        self.assertEqual(set(), refs.unresolved)

    def test_unknown_format_and_dangling_reference_are_errors(self):
        with self.assertRaises(ValueError):
            opencomputers.build_records(export(format=2), ItemRefs([]))
        with self.assertRaises(ValueError):
            opencomputers.build_records(export(methods={}), ItemRefs([]))


class AttachComponents(unittest.TestCase):
    def test_items_get_their_component_names_and_wiring_is_left_out(self):
        components = [
            {"name": "modem", "providers": ["a", "b"], "methods": {"send": "x"}},
            {"name": "gt_machine", "providers": ["a"], "methods": {"getEUStored": "y"}},
            {"name": "gt_machine", "providers": ["cable"], "methods": {"getName": "z"}},
            {"name": "empty", "providers": ["b"], "methods": {}}]
        items = [{"key": "a"}, {"key": "b"}, {"key": "cable"}, {"key": "none", "ocComponents": ["stale"]}]
        self.assertEqual(2, opencomputers.attach_components(items, components))
        self.assertEqual([{"key": "a", "ocComponents": ["gt_machine", "modem"]},
                          {"key": "b", "ocComponents": ["modem"]},
                          {"key": "cable"},
                          {"key": "none"}], items)


class Compare(unittest.TestCase):
    methods = {name: {"docHash": "d", "codeHash": "c"} for name in ("same", "doc", "code", "blank", "idle", "new")}
    used = {"same", "doc", "code", "blank", "new"}

    def row(self, method_id, doc="d", code="c"):
        return {"id": method_id, "docHash": doc, "codeHash": code}

    def test_each_row_is_classified(self):
        report = opencomputers.compare(self.methods, self.used, [
            self.row("same"), self.row("doc", doc="old"), self.row("code", code="old"),
            self.row("blank", "", ""), self.row("idle"), self.row("removed"), self.row("lua:x#y", "", "")])
        self.assertEqual(["new"], report["new"])
        self.assertEqual(["doc"], report["doc_changed"])
        self.assertEqual(["code"], report["code_changed"])
        self.assertEqual(["removed"], report["gone"])
        self.assertEqual(["lua:x#y"], report["manual"])
        self.assertEqual(["idle"], report["unused"])
        self.assertEqual(["blank"], report["fillable"])

    def test_duplicate_id_is_an_error(self):
        with self.assertRaises(ValueError):
            opencomputers.compare(self.methods, self.used, [self.row("same"), self.row("same")])

    def test_filling_keeps_existing_hashes(self):
        head = {"schema": {"fields": [{"name": name} for name in ("id", "docHash", "codeHash")]}, "data": []}
        table = opencomputers.filled_table(head, [self.row("doc", "old", "")], self.methods)
        self.assertEqual([["doc", "old", "c"]], table["data"])


if __name__ == "__main__":
    unittest.main()
