"""巫术手写书页的关联物品。

这些书页在游戏里只有文字，导出不带物品引用。这里按正文里写出的游戏内中文名认物品，补进条目的
linkedItems；认名认不出来、又明显相关的少数几处在下面的表里写明。
"""

import re
from collections import defaultdict

# 只认原版与巫术的物品：同名的凿子、格雷等变体不是书里说的东西。原版优先。
MODS = ("minecraft", "witchery")
# 观察日记与酿造手册是叙述文字，不做认名，只用下面的表。
PROSE_BOOKS = ("witchery.cauldronbook", "witchery.vampirebook")

# 书里的写法与物品名不一致。
ALIASES = {
    "红蘑菇": ("minecraft:red_mushroom",),
    "棕蘑菇": ("minecraft:brown_mushroom",),
    "蘑菇": ("minecraft:red_mushroom", "minecraft:brown_mushroom"),
    "绑定的寻路石": ("witchery:ingredient:12",),
    # 重名物品（另一个是作物方块或别的方块）：取书中配方页引用的、能拿来用的那个。
    "恶魔之心": ("witchery:ingredient:23",),
    "密网": ("witchery:ingredient:56",),
    "苦艾": ("witchery:ingredient:111",),
    "狼毒草": ("witchery:ingredient:156",),
    "大蒜": ("witchery:garlic",),
    "魔镜": ("witchery:mirrorblock",),
    "胡萝卜": ("minecraft:carrot",),
    "马铃薯": ("minecraft:potato",),
}
# 熏气表左列写的是木头种类，实际投入的是树苗。
OVEN_SAPLINGS = {
    "橡木": "minecraft:sapling", "白桦": "minecraft:sapling:2", "云杉": "minecraft:sapling:1",
    "赤杨": "witchery:witchsapling:1", "山楂": "witchery:witchsapling:2", "山梨": "witchery:witchsapling",
}
# 草药学页面只写植物名：种子与主要收获物。
PLANT_PRODUCTS = {
    "颠茄": ("witchery:seedsbelladonna", "witchery:ingredient:21"),
    "曼德拉草": ("witchery:seedsmandrake", "witchery:ingredient:22"),
    "水洋蓟": ("witchery:seedsartichoke", "witchery:ingredient:69"),
    "雪铃花": ("witchery:seedssnowbell", "witchery:ingredient:78"),
    "狼毒草": ("witchery:seedswolfsbane",),
}
# (书, 条目 key) → 该章讲的器具。None 表示书的第一章。
ENTRY_ITEMS = {
    ("witchery.oven", None): ("witchery:witchesovenidle", "witchery:ingredient:27"),
    ("witchery.distilling", None): ("witchery:distilleryidle", "witchery:ingredient:27"),
    ("witchery.rites", None): ("witchery:chalkheart", "witchery:chalkritual", "witchery:chalkotherwhere",
                               "witchery:chalkinfernal", "witchery:altar"),
    ("witchery.brews", None): ("witchery:kettle",),
    ("witchery.burning", None): ("witchery:brazier",),
    ("witchery.wands", None): ("witchery:mysticbranch",),
    ("witchery.cauldronbook", "introduction"): ("witchery:cauldron",),
    ("witchery.cauldronbook", "rituals2"): ("witchery:ingredient:12", "witchery:ingredient:25"),
    ("witchery.vampirebook", "ritual2"): ("witchery:boline", "witchery:glassgoblet"),
    ("witchery.vampirebook", "ritual5"): ("witchery:glassgoblet",),
    ("witchery.vampirebook", "finalpowers"): ("witchery:glassgoblet",),
}

CODE = re.compile("§.")
LISTED = re.compile(r"^§8>§0 *(.+)$", re.M)
MARKED = re.compile(r"§[0-9a-fo]([^§\n]+)§")
TABLE_ROW = re.compile(r"^(\S+) +§8", re.M)


def _name_index(items):
    """中文名 → 物品 key 列表。同一注册名的多个损耗值或 NBT 变体只取最基本的一个。"""
    found = defaultdict(lambda: defaultdict(dict))
    for item in items:
        key, name = item.get("key"), item.get("translatedName")
        if not key or not name:
            continue
        mod, _, rest = (item.get("rawKey") or key).partition(":")
        if mod not in MODS or rest.endswith(":32767"):
            continue
        registry, _, meta = rest.partition(":")
        rank = (bool(item.get("rawKey") and item.get("nbt")), int(meta) if meta.isdigit() else 0, len(key), key)
        found[name][mod].setdefault(registry, []).append(rank)
    index = {}
    for name, mods in found.items():
        registries = next(mods[mod] for mod in MODS if mod in mods)
        index[name] = [min(ranks)[-1] for _, ranks in sorted(registries.items())]
    return index


def _names(book_id, page):
    """书页里写出的物品名候选。"""
    text = page.get("text", "")
    if page.get("type") == "plant":
        return [CODE.sub("", text).strip()]
    names = [CODE.sub("", match) for match in LISTED.findall(text)]
    names += MARKED.findall(text)
    return [name.strip().removesuffix("（可选）").strip() for name in names]


def link_witchery_items(books, items) -> int:
    """给巫术书的条目补 linkedItems（就地修改）；返回补充的关联条数。可重复调用。"""
    index = _name_index(items)
    keys = {item.get("key") for item in items}
    added = 0
    for book in books:
        book_id = book["id"]
        if not book_id.startswith("witchery."):
            continue
        for order, entry in enumerate(book.get("entries", [])):
            wanted = list(ENTRY_ITEMS.get((book_id, entry["key"]), ()))
            if order == 0:
                wanted += ENTRY_ITEMS.get((book_id, None), ())
            if book_id not in PROSE_BOOKS:
                for page in entry.get("pages", []):
                    for name in _names(book_id, page):
                        wanted += ALIASES.get(name) or index.get(name, ())
                        if page.get("type") == "plant":
                            wanted += PLANT_PRODUCTS.get(name, ())
                    if book_id == "witchery.oven":
                        wanted += [OVEN_SAPLINGS[wood] for wood in TABLE_ROW.findall(page.get("text", ""))
                                   if wood in OVEN_SAPLINGS]
            present = {ref["key"] for field in ("displayItems", "linkedItems") for ref in entry.get(field) or ()}
            extra = [{"key": key} for key in dict.fromkeys(wanted) if key in keys and key not in present]
            if extra:
                entry["linkedItems"] = [*(entry.get("linkedItems") or []), *extra]
                added += len(extra)
    return added
