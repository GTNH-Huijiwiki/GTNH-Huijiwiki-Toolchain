"""将 BetterQuesting DefaultQuests 和中文语言文件导出为 Wiki JSON 数据页（split_all.py quests）。

输入来自 GTNH-Dumper 复制到 dumps/betterquesting/ 的任务书源文件。
"""

import base64
import gzip
import json
from pathlib import Path
import re
import struct
import textwrap

from bounded_json import DEFAULT_MAX_BYTES, validate_limit

TYPE_SUFFIX = re.compile(r"^(.*):(\d+)$")


def read_lang(path):
    translations = {}
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        key, sep, value = line.partition("=")
        if sep:
            # 同名键沿用语言文件中最后一次定义；译文中的等号和空格不丢失。
            translations[key.strip()] = value
    return translations


def quest_id(high, low):
    """BQ 的两个有符号 long 按大端拼接，再编码为不带填充的 URL-safe Base64。"""
    if any(type(value) is not int or not -(1 << 63) <= value < (1 << 63)
           for value in (high, low)):
        raise ValueError("任务 ID 必须由两个有符号 64 位整数构成")
    return base64.urlsafe_b64encode(struct.pack(">qq", high, low)).decode("ascii").rstrip("=")


def normalize_nbt(value, tag_type=None):
    """去掉 NBT 类型后缀，列表转数组；ID 和其他 long 使用无损字符串。"""
    if tag_type == 9 and isinstance(value, dict):
        entries = []
        for key, child in value.items():
            match = TYPE_SUFFIX.fullmatch(key)
            if not match or not match[1].isdecimal():
                raise ValueError(f"无效的 NBT 列表索引: {key}")
            entries.append((int(match[1]), normalize_nbt(child, int(match[2]))))
        entries.sort(key=lambda entry: entry[0])
        if len({index for index, _ in entries}) != len(entries):
            raise ValueError("NBT 列表包含重复索引")
        return [child for _, child in entries]
    if isinstance(value, list):
        return [normalize_nbt(child) for child in value]
    if not isinstance(value, dict):
        return str(value) if tag_type == 4 else value
    result = {}
    for key, child in value.items():
        match = TYPE_SUFFIX.fullmatch(key)
        name, kind = (match[1], int(match[2])) if match else (key, None)
        if name.endswith("IDHigh") and kind == 4:
            prefix = name[:-4]
            low = prefix + "Low:4"
            if low not in value:
                raise ValueError(f"缺失 ID 低位: {low}")
            name, converted = prefix, quest_id(child, value[low])
        elif name.endswith("IDLow") and kind == 4:
            if name[:-3] + "High:4" not in value:
                raise ValueError(f"缺失 ID 高位: {name}")
            continue
        else:
            converted = normalize_nbt(child, kind)
        if name in result:
            raise ValueError(f"去除 NBT 类型后缀后字段冲突: {name}")
        result[name] = converted
    return result


def read_record(path):
    try:
        record = normalize_nbt(json.loads(path.read_text(encoding="utf-8-sig")))
        if not isinstance(record, dict):
            raise ValueError("记录必须是 JSON 对象")
        return record
    except (ValueError, TypeError) as exc:
        raise ValueError(f"{path}: {exc}") from exc


def localize(record, kind, translations, missing):
    id_field = "questID" if kind == "quest" else "questLineID"
    try:
        identifier = record[id_field]
        properties = record["properties"]["betterquesting"]
        for field in ("name", "desc"):
            original = properties[field]
            if not isinstance(original, str):
                raise ValueError(f"{id_field}={identifier}: {field} 不是文本")
            key = f"betterquesting.{kind}.{identifier}.{field}"
            if key not in translations:
                missing.append(key)
            original_field = "originalName" if field == "name" else "originalDesc"
            properties[original_field] = original
            properties[field] = translations.get(key, original).replace("%n", "\n")
        record["properties"]["betterquesting"] = dict(sorted(properties.items()))
    except (KeyError, TypeError) as exc:
        raise ValueError(f"任务记录缺少 ID 或 properties.betterquesting.name/desc: {record.get(id_field)}") from exc


def read_order(path):
    order = []
    for number, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        if not line.strip():
            continue
        identifier, sep, _ = line.partition(":")
        identifier = identifier.strip().rstrip("=")
        if not sep or not re.fullmatch(r"[A-Za-z0-9_-]{22}", identifier):
            raise ValueError(f"{path}:{number}: 无效的任务线顺序记录")
        if identifier in order:
            raise ValueError(f"{path}:{number}: 重复的任务线 ID {identifier}")
        order.append(identifier)
    return order


def _values(container):
    if isinstance(container, dict):
        return list(container.values())
    return container if isinstance(container, list) else []


def _plain_key(stack):
    """不含 NBT 的堆栈 key：id 加非零 :Damage。"""
    damage = int(stack.get("Damage") or 0)
    return stack["id"] + (f":{damage}" if damage else "")


def attach_item_keys(record, item_keys):
    """把 Dumper 记录的物品 key（itemKeys.json）写到带 NBT 的堆栈的 key 字段；返回写入数。

    item_keys[任务ID] = {icon, tasks: {序号: [key…]}, rewards: {序号: [key…]}}，列表与 requiredItems、
    rewards/choices 一一对应。只有 key 与 id:Damage 不同（物品带 NBT，物品库中是单独的变体）时才写，
    线上据此显示改名的奖励等变体，而不是基础物品。
    """
    entry = item_keys.get(record.get("questID"))
    if not isinstance(entry, dict):
        return 0
    count = 0

    def apply(stacks, keys):
        nonlocal count
        for stack, key in zip(_values(stacks), keys if isinstance(keys, list) else []):
            if isinstance(stack, dict) and isinstance(stack.get("id"), str) and isinstance(key, str)                     and key != _plain_key(stack):
                stack["key"] = key
                count += 1

    icon = record.get("properties", {}).get("betterquesting", {}).get("icon")
    if isinstance(icon, dict):
        apply([icon], [entry.get("icon")])
    for kind, fields in (("tasks", ("requiredItems",)), ("rewards", ("rewards", "choices"))):
        groups = entry.get(kind) if isinstance(entry.get(kind), dict) else {}
        for part in _values(record.get(kind)):
            if not isinstance(part, dict):
                continue
            keys = groups.get(str(part.get("index")))
            for field in fields:
                if field in part:
                    apply(part[field], keys)
    return count


# 空 NBT（nbt: "{}"）的固定哈希后缀；物品库中已有裸 key 以外的情况会退行掉它。
_EMPTY_NBT_SUFFIX = "_gLuB0gegBqh1aRe"
_WILDCARD = 32767


def _quest_stacks(record):
    """任务里会按物品记录显示的堆栈：图标、物品要求、奖励与可选奖励。"""
    icon = record.get("properties", {}).get("betterquesting", {}).get("icon")
    if isinstance(icon, dict):
        yield icon
    for kind, fields in (("tasks", ("requiredItems",)), ("rewards", ("rewards", "choices"))):
        for part in _values(record.get(kind)):
            if not isinstance(part, dict):
                continue
            for field in fields:
                yield from (stack for stack in _values(part.get(field)) if isinstance(stack, dict))


def _lowest_variants(published):
    """注册名 -> 物品库中元数据最小的 key。

    published 是 key -> rawKey 的映射时，只有 NBT 变体的注册名（如树枝魔杖）取第一个变体。
    """
    lowest = {}
    for key in published:
        registry, separator, meta = key.rpartition(":")
        if separator and ":" in registry and meta.isdigit():
            if registry not in lowest or int(meta) < lowest[registry][0]:
                lowest[registry] = (int(meta), key)
    variants = {registry: key for registry, (_, key) in lowest.items()}
    if isinstance(published, dict):
        for key in sorted(published):
            if published[key]:
                variants.setdefault(published[key], key)
    return variants


def resolve_stack_keys(record, published, renamed=None, lowest=None):
    """物品库里查不到的堆栈，把对应记录的 key 写到 key 字段；返回写入数。

    任务书存的是游戏里的写法，与物品库的 key 有三处不同：任意元数据（:32767）、空 NBT 的哈希后缀
    （物品库退行为裸 key）、要素展示物品（物品库按要素英文名改过 key，由 renamed 给出）。
    """
    renamed = renamed or {}
    lowest = _lowest_variants(published) if lowest is None else lowest
    count = 0
    for stack in _quest_stacks(record):
        if not isinstance(stack.get("id"), str):
            continue
        key = stack.get("key") or _plain_key(stack)
        if key in published:
            continue
        found = renamed.get(key)
        if not found and key.endswith(_EMPTY_NBT_SUFFIX):
            found = key[:-len(_EMPTY_NBT_SUFFIX)]
        if not found and int(stack.get("Damage") or 0) == _WILDCARD and not stack.get("key"):
            found = stack["id"] if stack["id"] in published else lowest.get(stack["id"])
        if found in published:
            stack["key"] = found
            count += 1
    return count


def read_packed(path):
    """读取单文件任务书 DefaultQuests.json.gz（整合包 2.9.3 起），返回与目录形式等价的记录。

    questDatabase 的每一项等于目录形式里一个任务文件，questLines 的每一项等于 QuestLine.json，
    其 quests 列表就是任务线布局；顺序用任务线自带的 order 字段。
    """
    with gzip.open(path, "rt", encoding="utf-8-sig") as handle:
        data = normalize_nbt(json.load(handle))
    try:
        quests, lines = list(data["questDatabase"]), list(data["questLines"])
    except (KeyError, TypeError) as exc:
        raise ValueError(f"{path}: 不是有效的 DefaultQuests.json.gz（缺少 questDatabase 或 questLines）") from exc
    return quests, lines


def build_records(source, translations, item_keys=None, published=None, renamed=None):
    missing, quests, lines = [], {}, {}
    warnings = []
    packed = source.is_file()
    if packed:
        packed_quests, packed_lines = read_packed(source)
        quest_records = [(record, source) for record in packed_quests]
    else:
        quest_records = [(read_record(path), path) for path in sorted((source / "Quests").rglob("*.json"))]
    lowest = _lowest_variants(published) if published else {}
    for record, label in quest_records:
        localize(record, "quest", translations, missing)
        if item_keys:
            attach_item_keys(record, item_keys)
        if published:
            resolve_stack_keys(record, published, renamed, lowest)
        identifier = record["questID"]
        if identifier in quests:
            raise ValueError(f"重复的任务 ID {identifier}: {label}")
        quests[identifier] = record
    if packed:
        line_items = [(record, record.pop("quests", [])) for record in packed_lines]
    else:
        line_items = []
        for path in sorted((source / "QuestLines").glob("*/QuestLine.json")):
            line_items.append((read_record(path),
                               [read_record(p) for p in sorted(path.parent.glob("*.json")) if p != path]))
    for record, placements in line_items:
        localize(record, "questline", translations, missing)
        identifier = record["questLineID"]
        if identifier in lines:
            raise ValueError(f"重复的任务线 ID {identifier}: {source}")
        seen = set()
        for placement in placements:
            quest = placement.get("questID")
            if not isinstance(quest, str):
                raise ValueError(f"任务线 {identifier} 的布局记录缺少 questID")
            if quest not in quests:
                warnings.append(f"任务线 {identifier} 引用了不存在的任务: {quest}")
            if quest in seen:
                raise ValueError(f"任务线 {identifier} 包含重复任务: {quest}")
            seen.add(quest)
        record["quests"] = sorted(placements, key=lambda placement: placement["questID"])
        lines[identifier] = record
    if not quests or not lines:
        raise ValueError(f"{source}: 未找到任务或任务线")
    if packed:
        order = [record["questLineID"] for record in sorted(lines.values(), key=lambda record: record["order"])]
        if sorted(record["order"] for record in lines.values()) != list(range(len(lines))):
            raise ValueError("DefaultQuests.json.gz 中的任务线 order 不是 0..N-1 的排列")
    else:
        order = read_order(source / "QuestLinesOrder.txt")
        if set(order) != set(lines):
            raise ValueError("QuestLinesOrder.txt 与 QuestLines 中的任务线 ID 不一致")
    for record in quests.values():
        for prerequisite in record.get("preRequisites", []):
            if prerequisite.get("questID") not in quests:
                warnings.append(f"任务 {record['questID']} 的前置任务不存在: {prerequisite}")
    ordered_lines = []
    for index, identifier in enumerate(order):
        lines[identifier]["order"] = index
        ordered_lines.append(lines[identifier])
    return ordered_lines, [quests[key] for key in sorted(quests)], missing, warnings


def pretty_array_pages(records, field, max_bytes=DEFAULT_MAX_BYTES):
    """两空格缩进的 JSON 分页；缩进、分隔符和末尾换行均计入 UTF-8 字节数。"""
    validate_limit(max_bytes)
    prefix = ('{\n  ' + json.dumps(field, ensure_ascii=False) + ': [\n').encode("utf-8")
    suffix = b"\n  ]\n}\n"
    separator = b",\n"
    shell_size = len(prefix) + len(suffix)
    if shell_size > max_bytes:
        raise ValueError(f"JSON 外层结构超过分页上限: {shell_size} > {max_bytes}")
    batch, size = [], shell_size
    for record in records:
        text = json.dumps(record, ensure_ascii=False, indent=2, allow_nan=False)
        data = textwrap.indent(text, "    ").encode("utf-8")
        if shell_size + len(data) > max_bytes:
            raise ValueError(f"单条 {field} 记录含缩进后超过分页上限: {shell_size + len(data)} > {max_bytes}")
        cost = len(data) + (len(separator) if batch else 0)
        if batch and size + cost > max_bytes:
            yield prefix + separator.join(batch) + suffix
            batch, size = [], shell_size
        size += len(data) + (len(separator) if batch else 0)
        batch.append(data)
    if batch:
        yield prefix + separator.join(batch) + suffix


def export_quests(source, lang, destination, *, max_bytes=DEFAULT_MAX_BYTES,
                  strict_translations=False, dry_run=False, item_keys=None, published=None, renamed=None):
    lines, quests, missing, warnings = build_records(source, read_lang(lang), item_keys, published, renamed)
    if missing and strict_translations:
        raise ValueError(f"缺少 {len(missing)} 项汉化，例如 {missing[0]}")
    # 两类页面全部完成解析、引用校验和字节限制检查后再写入。
    pages = {
        "QuestLines": list(pretty_array_pages(lines, "questLines", max_bytes)),
        "Quests": list(pretty_array_pages(quests, "quests", max_bytes)),
    }
    destination = destination.resolve()
    root = destination / "Questbook"
    stale = []
    for category, content in pages.items():
        folder = root / category
        if not folder.resolve().is_relative_to(destination):
            raise ValueError(f"输出目录越出目标版本目录: {folder}")
        for path in folder.glob("*.json"):
            if path.stem.isdecimal():
                if not path.resolve().is_relative_to(destination):
                    raise ValueError(f"生成页越出目标版本目录: {path}")
                if path.name not in {f"{index}.json" for index in range(len(content))}:
                    stale.append(path)
    if not dry_run:
        for category, content in pages.items():
            folder = root / category
            folder.mkdir(parents=True, exist_ok=True)
            for index, data in enumerate(content):
                path = folder / f"{index}.json"
                # 内容未改变时保留 mtime，避免工具链重复安排上传。
                if not path.exists() or path.read_bytes() != data:
                    path.write_bytes(data)
        for path in stale:
            path.unlink()
    return {"questLines": len(lines), "quests": len(quests), "missing": missing, "warnings": warnings,
            "pages": {category: len(content) for category, content in pages.items()},
            "maxPageBytes": max(len(data) for content in pages.values() for data in content)}
