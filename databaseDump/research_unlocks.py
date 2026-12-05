"""研究的解锁条件：扫描条件何时生效，以及写死在各模组事件代码里、导出器读不到的特殊条件。

SPECIAL_UNLOCKS 的每一条都对照源码写成；整合包或模组更新后需要复核。写进研究记录的字段是
SpecialUnlock = {"Text": 说明, "Item": 物品 key（可无）}。说明里的 {item} 由线上模块换成该物品，
其余按维基语法显示（只用内链，模板不会展开）。Item 同时计入物品的 researchKeys。
"""

# 研究 Key → (说明, 物品 key 或 None)
SPECIAL_UNLOCKS = {
    # 神秘时代 ItemEldritchObject#onItemRightClick；Thaumic Machina PlayerEventHandler
    "CRIMSON": ("手持{item}右键，即完成。", "Thaumcraft:ItemEldritchObject:1"),
    "@CRIMSON_PHILOSOPHY": ("手持{item}右键，即完成。", "Thaumcraft:ItemEldritchObject:1"),
    # 神秘时代 WarpEvents#checkWarpEvent：只计永久与普通扭曲
    "BATHSALTS": ("有效[[扭曲]]超过 10 点时，由扭曲事件给予线索。", None),
    "ELDRITCHMINOR": ("有效[[扭曲]]超过 25 点时，由扭曲事件完成，并给予研究点。", None),
    "ELDRITCHMAJOR": ("有效[[扭曲]]超过 50 点时，由扭曲事件完成，并给予研究点。", None),
    # 神秘时代 TileEldritchPortal
    "ENTEROUTER": ("通过邪术传送门首次进入[[外域]]时完成。", None),
    # Forbidden Magic ProfaneWandUpdate、VillagerHereticManager
    "ROD_profane": ("携带以{item}为杖柄、尚未立约的法杖时即完成；这种法杖可向村民用绿宝石和木棍换得。",
                    "ForbiddenMagic:WandCores:5"),
    # Automagy EntityAvaricePearl#onImpact
    "AVARICIOUS": ("完成“贪婪箱子”后，向地上的掉落物投掷{item}，直到珍珠碎裂，即获得线索；"
                   "掉落物堆数越多、尝试次数越多，越容易碎裂。", "Automagy:avaricePearl"),
    # Gadomancy RegisteredManipulations、GrowingNodeBehavior、TileExtendedNode（ResearchHelper 要求前置已完成）
    "GADOMANCY.GROWING": ("用{item}将灵气节点变为生长节点时，附近约 12 格内前置已完成的玩家完成本研究。",
                          "gadomancy:BlockNodeManipulator:5"),
    "GADOMANCY.GROWING_GROWTH": ("生长节点吸收源质时，附近约 6 格内前置已完成的玩家完成本研究。", None),
    "GADOMANCY.GROWING_ATTACK": ("生长节点从其他节点汲取源质时，附近约 16 格内前置已完成的玩家完成本研究。", None),
    "GADOMANCY.GROWING_AGGRESSION": ("生长节点电击生物时，附近约 6 格内前置已完成的玩家完成本研究。", None),
    # Tainted Magic TaintedMagicEventHandler#giveResearch 要求 CREATIONSHARD，整合包脚本已移除该研究
    "CREATION": ("原触发条件要求先完成一项已被整合包移除的研究，正常游玩无法获得。", None),
    # 没有研究要素的研究不会从扫描中得到线索（ResearchManager#createClue）
    "planarClouds": ("本研究没有研究要素，扫描不会给出线索，正常游玩无法获得。", None),
    "leviathan": ("本研究没有研究要素，扫描不会给出线索，正常游玩无法获得。", None),
}


def special_unlock(key):
    """研究记录的 SpecialUnlock 字段值；没有特殊条件时返回 None。"""
    if key not in SPECIAL_UNLOCKS:
        return None
    text, item = SPECIAL_UNLOCKS[key]
    return {"Text": text, "Item": item} if item else {"Text": text}


def annotate(research):
    value = special_unlock(research.get("Key"))
    return {**research, "SpecialUnlock": value} if value else research


def scan_triggers_effective(research) -> bool:
    """扫描条件是否起作用：神秘时代只给有研究要素的隐藏、失落研究发线索，自动解锁的研究进世界即完成。

    与线上 模块:条目/研究章节 的判断一致。
    """
    return bool((research.get("IsHidden") or research.get("IsLost"))
                and not research.get("IsAutoUnlock") and research.get("Aspects"))
