"""统一接缝 IR —— 与领域无关的中间表示。

任何"分块生成"的产物都可以归约为两条并行序列：

  * units   ：生成单位（乐谱的小节 / 文本的句子 / 代码的函数 / 分镜的镜头）
  * tracks  ：在 units 上采样的信号轨迹（音高 / 主题词 / 符号名 / 画面主体）

接缝的判定只看两件事：
  1. 一条 track 是否在若干 units 内消失（静默 / 断线）—— gap
  2. 它再次出现时，值是否发生了无准备的跳变 —— jump

以及产物是否为这次断裂提供了「认领」—— 收束（prepare）、
续接（respond）、结构声明（declared）。断裂 + 无认领 = 接缝；
断裂 + 有认领 = 气口。

本模块只定义数据结构与纯 IO，不含任何领域知识或判定逻辑。
"""
from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Any


@dataclass
class Unit:
    """一个生成单位。index 全局递增；block 标记它来自哪次生成调用。"""
    index: int
    block: int
    label: str = ""
    text: str = ""


@dataclass
class Sample:
    """一条信号在某个 unit 上的取值。缺采样即视为该信号在此静默。"""
    unit: int
    value: Any


@dataclass
class Track:
    """信号轨迹。kind 决定 jump 的距离函数：
      numeric —— 数值绝对差（归一化到 0..1）
      set     —— 集合 Jaccard 距离
      label   —— 相等 0 / 不等 1
    """
    name: str
    kind: str = "set"                    # numeric | set | label
    samples: list[Sample] = field(default_factory=list)
    scale: float = 1.0                   # numeric 的归一化分母；set/label 忽略

    def by_unit(self) -> dict[int, Any]:
        return {s.unit: s.value for s in self.samples}


@dataclass
class Mark:
    """产物的「认领」标记：断裂前后的收束/续接/结构声明。"""
    unit: int
    kind: str                            # prepare | respond | declared
    detail: str = ""


@dataclass
class IR:
    """统一接缝 IR。domain 仅作溯源标签，判定器不读取它。"""
    domain: str
    units: list[Unit] = field(default_factory=list)
    tracks: list[Track] = field(default_factory=list)
    marks: list[Mark] = field(default_factory=list)
    provenance: dict[str, Any] = field(default_factory=dict)

    def n_units(self) -> int:
        return len(self.units)

    def block_of(self, index: int) -> int:
        for u in self.units:
            if u.index == index:
                return u.block
        return -1

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def validate(self) -> list[str]:
        """返回结构错误列表；空列表 = 合法。"""
        errs: list[str] = []
        idxs = [u.index for u in self.units]
        if len(idxs) != len(set(idxs)):
            errs.append("unit.index 有重复")
        if idxs != sorted(idxs):
            errs.append("unit.index 未递增")
        used = set(idxs)
        for t in self.tracks:
            if t.kind not in ("numeric", "set", "label"):
                errs.append(f"track {t.name}: 未知 kind={t.kind}")
            for s in t.samples:
                if s.unit not in used:
                    errs.append(f"track {t.name}: 采样 unit={s.unit} 不存在")
        for m in self.marks:
            if m.kind not in ("prepare", "respond", "declared"):
                errs.append(f"mark: 未知 kind={m.kind}")
            if m.unit not in used:
                errs.append(f"mark: unit={m.unit} 不存在")
        return errs


def distance(kind: str, a: Any, b: Any, scale: float = 1.0) -> float:
    """归一化距离，返回 0..1（越大越像无准备跳变）。纯函数，可单测。"""
    if kind == "numeric":
        try:
            d = abs(float(a) - float(b)) / max(scale, 1e-9)
        except (TypeError, ValueError):
            return 1.0
        return max(0.0, min(1.0, d))
    if kind == "label":
        return 0.0 if a == b else 1.0
    if kind == "set":
        sa, sb = set(a or ()), set(b or ())
        if not sa and not sb:
            return 0.0
        union = sa | sb
        return 1.0 - len(sa & sb) / len(union) if union else 0.0
    return 1.0
