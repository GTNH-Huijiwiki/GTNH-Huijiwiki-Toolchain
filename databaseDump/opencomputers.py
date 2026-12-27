"""开放式电脑的接口数据：拆分 GTNH-Dumper 的 ocapi.json，并核对维基上的中文标注表。

    python split_all.py opencomputers        # ocapi.json → OpenComputers/{Methods,Components,Values}
    python opencomputers.py notes            # 只读：当前版本的数据页与标注表有哪些差异
    python opencomputers.py notes --output ApiNotes.tabx    # 另存一份按当前导出补齐空哈希的标注表

导出随版本走；标注表 Data:OpenComputers/ApiNotes 不带版本号，人工在维基上维护，本工具只读不上传。
"""

import argparse
import json
import sys
from pathlib import Path

NOTES_TITLE = "Data:OpenComputers/ApiNotes/{}.tabx"
FORMAT = 1
HASHES = ("docHash", "codeHash")


def provider_keys(ref, refs):
    """提供组件的物品 key。非托管硬盘、战利品软盘这类 NBT 变体在物品表里对不上时归到原物品。"""
    found = refs.resolve(ref)
    if not found and ref.get("nbt") and ref["key"] in refs.keys:
        refs.unresolved.discard((ref["key"], ref["nbt"]))
        return [ref["key"]]
    return found or [ref["key"]]


def build_records(data, refs):
    """ocapi.json → (函数记录, 组件记录, 返回对象记录)。提供组件的物品换成物品表的 key；problems 不上传。"""
    if data.get("format") != FORMAT:
        raise ValueError(f"不认识的 ocapi.json 格式: {data.get('format')!r}（支持 {FORMAT}）")
    methods = [{"id": method_id, **info} for method_id, info in sorted(data["methods"].items())]
    known = {record["id"] for record in methods}
    components = []
    for component in data["components"]:
        record = dict(component)
        record["providers"] = list(dict.fromkeys(
            key for ref in component.get("providers", []) for key in provider_keys(ref, refs)))
        components.append(record)
    values = data.get("values", [])
    missing = {method_id for record in components + values for method_id in record["methods"].values()} - known
    if missing:
        raise ValueError(f"组件引用了函数表里没有的主键: {sorted(missing)[:5]}")
    return methods, components, values


def attach_components(items, components):
    """物品记录加 ocComponents：该物品能提供的组件名，即组件记录 providers 的反向索引。返回带该字段的物品数。

    没有函数的组件不记；线缆、管道和机器外壳也算 gt_machine（没有 getEUStored），不记。
    """
    names = {}
    for record in components:
        wiring = record["name"] == "gt_machine" and "getEUStored" not in record["methods"]
        if not record["methods"] or wiring:
            continue
        for key in record["providers"]:
            names.setdefault(key, set()).add(record["name"])
    count = 0
    for item in items:
        found = names.get(item.get("key"))
        if found:
            item["ocComponents"] = sorted(found)
            count += 1
        else:
            item.pop("ocComponents", None)
    return count


def compare(methods, used, rows):
    """对照导出与标注表。methods: {id: 函数记录}；used: 有组件或返回对象提供的 id；rows: 标注表的行。

    两列哈希都空、导出里又没有的行是手工行（Lua 库函数、纳米机器指令），不算删除。
    """
    noted = {}
    for row in rows:
        if row["id"] in noted:
            raise ValueError(f"标注表主键重复: {row['id']}")
        noted[row["id"]] = row
    report = {name: [] for name in ("new", "doc_changed", "code_changed", "gone", "manual", "unused", "fillable")}
    report["new"] = sorted(used - noted.keys())
    for method_id, row in noted.items():
        method = methods.get(method_id)
        if method is None:
            blank = not any(row.get(name) for name in HASHES)
            report["manual" if blank else "gone"].append(method_id)
            continue
        if method_id not in used:
            report["unused"].append(method_id)
        for name, changed in (("docHash", "doc_changed"), ("codeHash", "code_changed")):
            if row.get(name) and row[name] != method.get(name):
                report[changed].append(method_id)
        if any(not row.get(name) and method.get(name) for name in HASHES):
            report["fillable"].append(method_id)
    return report


def read_split(directory):
    """拆分结果 → ({id: 函数记录}, 有组件或返回对象提供的 id)。"""
    def records(folder, field):
        paths = sorted(Path(directory, folder).glob("*.json"))
        if not paths:
            raise ValueError(f"缺少拆分结果 {Path(directory, folder)}，先运行 python split_all.py opencomputers")
        for path in paths:
            yield from json.loads(path.read_text(encoding="utf-8"))[field]

    methods = {record["id"]: record for record in records("Methods", "ocMethods")}
    used = {method_id
            for folder, field in (("Components", "ocComponents"), ("Values", "ocValues"))
            for record in records(folder, field)
            for method_id in record["methods"].values()}
    return methods, used


def fetch_notes():
    """线上标注表的全部分片 → (首片的表头, 行字典列表)。"""
    from wiki_session import post
    head, rows = None, []
    for part in range(100):
        result = post({"action": "query", "prop": "revisions", "rvprop": "content", "rvslots": "main",
                       "titles": NOTES_TITLE.format(part)})
        if "error" in result:
            raise RuntimeError(f"读取标注表失败: {result['error'].get('info', result['error'])}")
        page = next(iter(result["query"]["pages"].values()))
        if "missing" in page:
            break
        revision = page["revisions"][0]
        slot = revision.get("slots", {}).get("main", revision)
        table = json.loads(slot.get("*", slot.get("content")))
        head = head or table
        names = [field["name"] for field in table["schema"]["fields"]]
        rows.extend(dict(zip(names, row)) for row in table["data"])
    if head is None:
        raise RuntimeError(f"维基上没有标注表 {NOTES_TITLE.format(0)}")
    return head, rows


def filled_table(head, rows, methods):
    """按当前导出补齐空着的哈希，返回完整的表。已有的哈希不改：它记的是写说明时的版本。"""
    names = [field["name"] for field in head["schema"]["fields"]]
    data = []
    for row in rows:
        method = methods.get(row["id"], {})
        for name in HASHES:
            row = {**row, name: row.get(name) or method.get(name, "")}
        data.append([row.get(name, "") for name in names])
    return {**head, "data": data}


LABELS = {"new": "新增（标注表里没有）", "doc_changed": "英文原文变了", "code_changed": "实现变了",
          "gone": "导出里没有了", "manual": "手工行（导出不含）", "unused": "没有任何组件提供",
          "fillable": "哈希待补齐"}


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["notes"])
    parser.add_argument("--output", type=Path, help="把补齐哈希后的标注表写到这个文件（不上传）")
    parser.add_argument("--limit", type=int, default=20, help="每类最多列出几条")
    args = parser.parse_args(argv)

    import split_all  # 加载 .env 与版本目录
    split_all.configure_source(require_source=False)
    methods, used = read_split(Path(split_all.VERSION) / "OpenComputers")
    head, rows = fetch_notes()
    report = compare(methods, used, rows)
    print(f"版本 {split_all.VERSION_TAG}：组件函数 {len(used):,} 个，标注 {len(rows):,} 行")
    for name, ids in report.items():
        print(f"  {LABELS[name]}: {len(ids)}")
        if name in ("doc_changed", "code_changed", "gone"):
            for method_id in ids[:args.limit]:
                print(f"    {method_id}")
    if args.output:
        args.output.write_text(json.dumps(filled_table(head, rows, methods), ensure_ascii=False,
                                          separators=(",", ":")), encoding="utf-8")
        print(f"已写出 {args.output}")


if __name__ == "__main__":
    main()
