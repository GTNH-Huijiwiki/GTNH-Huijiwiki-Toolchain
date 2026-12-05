"""游戏内书籍：整理 GTNH-Dumper `books` 任务的 books/*.json，并给物品表挂 bookEntries。

一本书的条目单独成目录；Computronics 的手册页并入开放式电脑手册。

Dumper 写出的物品引用与配方相同（`{key, nbt?}`，key 是注册名加 damage）。这里按物品表换成最终的物品 key：
带 NBT 的按内容比较 NBT，`:32767` 展开为实际导出的子类型。查不到的保留原 key、记入报告，不参与关联。
"""

import json
from collections import defaultdict
from pathlib import Path

from nbt_identity import nbt_identity

# 条目里列出相关物品的两个字段决定物品表的关联；icon 与页内的材料不算。
ASSOCIATION_FIELDS = ("displayItems", "linkedItems")
ITEM_LIST_FIELDS = ("displayItems", "linkedItems", "items")
ITEM_FIELDS = ("item", "icon", "droppedItem")
# Computronics 的页面在游戏里是开放式电脑手册的一部分，手册路径带 computronics/ 前缀。
MANUAL, MANUAL_ADDON = "opencomputers", "computronics"


def text_format(book_id: str) -> str:
    """书中正文用的标记；新书必须在这里登记。"""
    if book_id == "botania":
        return "botania"
    if book_id == MANUAL:
        return "markdown"
    if book_id in ("witchery.cauldronbook", "witchery.vampirebook"):
        return "witcheryMarkup"
    if book_id.startswith("witchery."):
        return "minecraftCodes"
    raise ValueError(f"未登记正文格式的书: {book_id}")


def _merge_manual(books) -> list:
    """把 Computronics 的页面并入开放式电脑手册，条目 key、分类与跳转目标加前缀。"""
    by_id = {book["id"]: book for book in books}
    addon = by_id.get(MANUAL_ADDON)
    if addon is None:
        return books
    manual = by_id[MANUAL]
    prefix = MANUAL_ADDON + "/"
    for entry in addon.get("entries", []):
        moved = dict(entry, key=prefix + entry["key"])
        moved["category"] = moved["key"].rsplit("/", 1)[0]
        if "redirect" in moved:
            moved["redirect"] = prefix + moved["redirect"]
        manual["entries"].append(moved)
    manual.setdefault("categories", []).extend(
        dict(category, key=prefix + category["key"]) for category in addon.get("categories", []))
    return [book for book in books if book is not addon]


def load_books(source) -> list:
    """读取 books 目录下的全部书籍（report.json 除外）；顺序按文件名，文件内保持导出顺序。"""
    books = []
    for path in sorted(Path(source).glob("*.json")):
        if path.name != "report.json":
            books.extend(json.loads(path.read_text(encoding="utf-8")).get("books", []))
    ids = [book["id"] for book in books]
    if len(ids) != len(set(ids)):
        raise ValueError(f"书籍 id 重复: {ids}")
    return _merge_manual(books)


def _base(raw: str) -> str:
    head, sep, meta = raw.rpartition(":")
    return head if sep and meta.isdigit() and ":" in head else raw


class ItemRefs:
    """物品表上的索引：把导出里的物品引用解析为物品 key。"""

    def __init__(self, items):
        self.keys = set()
        self.by_nbt = defaultdict(set)
        self.by_raw = defaultdict(set)
        self.by_base = defaultdict(set)
        self.by_base_nbt = defaultdict(set)
        self.unresolved = set()
        for item in items:
            key = item.get("key")
            if not key:
                continue
            raw, nbt = item.get("rawKey") or key, item.get("nbt")
            self.keys.add(key)
            self.by_raw[raw].add(key)
            if not raw.endswith(":32767"):
                self.by_base[_base(raw)].add(key)
            if nbt:
                identity = nbt_identity(nbt)
                self.by_nbt[raw, identity].add(key)
                self.by_base_nbt[_base(raw), identity].add(key)

    def resolve(self, ref) -> list:
        """返回匹配的物品 key；查不到时返回空列表并记录。"""
        raw, nbt = ref["key"], ref.get("nbt")
        if raw.endswith(":32767"):
            base = raw[:-len(":32767")]
            found = self.by_base_nbt.get((base, nbt_identity(nbt)), ()) if nbt else self.by_base.get(base, ())
        elif nbt:
            found = self.by_nbt.get((raw, nbt_identity(nbt)), ())
        elif raw in self.keys:
            found = (raw,)
        else:
            variants = self.by_raw.get(raw, ())
            found = variants if len(variants) == 1 else ()
        if not found:
            self.unresolved.add((raw, nbt or ""))
        return sorted(found)

    def display(self, ref) -> list:
        """页面上要显示的 key：查不到时保留导出的原 key。"""
        return self.resolve(ref) or [ref["key"]]


def _convert(value, refs):
    """把记录里的物品引用换成 key 字符串，返回新的结构。"""
    if isinstance(value, list):
        return [_convert(entry, refs) for entry in value]
    if not isinstance(value, dict):
        return value
    result = {}
    for field, content in value.items():
        if field in ITEM_LIST_FIELDS and isinstance(content, list):
            result[field] = list(dict.fromkeys(key for ref in content for key in refs.display(ref)))
        elif field in ITEM_FIELDS and isinstance(content, dict) and "key" in content:
            result[field] = refs.display(content)[0]
        elif field == "materials":
            # 数量跟着材料走，保留对象。
            result[field] = [dict({k: v for k, v in material.items() if k != "nbt"},
                                  key=refs.display(material)[0]) for material in content]
        else:
            result[field] = _convert(content, refs)
    return result


def build_records(books, refs):
    """(书籍记录, {书籍 id: 条目记录})。

    书籍记录带所属模组 mod（书的物品的注册名前缀）与正文标记 format；条目带所属书籍 book 与书内顺序 order。
    """
    book_records, entry_records = [], {}
    for book in books:
        entries = book.get("entries", [])
        record = _convert({k: v for k, v in book.items() if k != "entries"}, refs)
        record["mod"] = book["item"]["key"].split(":", 1)[0]
        record["format"] = text_format(book["id"])
        record["entryCount"] = len(entries)
        book_records.append(record)
        entry_records[book["id"]] = [{"book": book["id"], "order": order, **_convert(entry, refs)}
                                     for order, entry in enumerate(entries)]
    return book_records, entry_records


def entries_by_item(books, refs) -> dict:
    """物品 key → ["书籍id:条目key", ...]，按书籍与条目的导出顺序。"""
    index = defaultdict(dict)
    for book in books:
        for entry in book.get("entries", []):
            link = f"{book['id']}:{entry['key']}"
            for field in ASSOCIATION_FIELDS:
                for ref in entry.get(field) or ():
                    for key in refs.resolve(ref):
                        index[key][link] = None
    return {key: list(links) for key, links in index.items()}


def attach_book_entries(items, books):
    """给物品写 bookEntries（无关联则去掉该字段）；返回 (带书籍条目的物品数, 查不到的引用)。"""
    refs = ItemRefs(items)
    index = entries_by_item(books, refs)
    count = 0
    for item in items:
        links = index.get(item.get("key"))
        if links:
            item["bookEntries"] = links
            count += 1
        else:
            item.pop("bookEntries", None)
    return count, sorted(refs.unresolved)
