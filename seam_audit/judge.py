"""统一接缝判定器 —— 领域无关。

从 ScoreIR 的 ``quality.phrase_continuation`` 抽出骨架：

    一次「进入」若其前有 ≥ gap_min 个单位的静默，且进入值与静默前的值
    跳变 > jump_max，记为「重启」。重启率 > max_restart ⇒ 接缝。

再补上气口工程的「认领」机制（这是原判据在乐谱里靠渐弱/级进隐含的部分）：
断裂前后若有收束(prepare)、续接(respond)、结构声明(declared)，
则这次断裂是有意义的标点 —— 气口，不算重启。

判定器只吃 IR，不认识领域。任何“先有静默、再有跳变、无人认领”的地方，
它就是接缝 —— 不管是乐句、段落、函数还是镜头。
"""
from __future__ import annotations

from dataclasses import dataclass, asdict
from typing import Any

from .ir import IR, Track, distance


@dataclass
class Entry:
    """一次「静默后的重新进入」。"""
    track: str
    last_unit: int
    new_unit: int
    gap: int
    jump: float
    block_cross: bool
    claim: list[str]                 # prepare / respond / declared 中命中的
    restart: bool


@dataclass
class Params:
    """判据参数。与 ScoreIR 默认值对齐：gap 4 / jump 0.6 / rate 0.45。"""
    gap_min: int = 4                 # 静默多少单位才算「断线」
    jump_max: float = 0.60           # 归一化跳变阈值；超过即「无准备跳变」
    max_restart: float = 0.45        # 重启率阈值；超过即判接缝
    claim_window: int = 2            # 认领标记距断点多少个单位内有效
    entry_on_adjacent: bool = False  # True=相邻采样也算一次进入（文本段落无静默时用）

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class TrackVerdict:
    track: str
    entries: int
    restarts: int
    rate: float
    seam: bool


@dataclass
class Verdict:
    ok: bool                         # True = 无接缝告警
    level: str                       # pass | warn | fail
    restart_rate: float
    tracks: list[TrackVerdict]
    entries: list[Entry]
    params: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok, "level": self.level,
            "restart_rate": round(self.restart_rate, 4),
            "tracks": [asdict(t) for t in self.tracks],
            "entries": [asdict(e) for e in self.entries],
            "params": self.params,
        }


def _claimed(ir: IR, track: Track, last: int, new: int, w: int) -> list[str]:
    """断点 [last, new] 附近是否有认领标记。"""
    kinds: set[str] = set()
    for m in ir.marks:
        if m.kind == "prepare" and last - w <= m.unit <= last:
            kinds.add("prepare")
        elif m.kind == "respond" and new <= m.unit <= new + w:
            kinds.add("respond")
        elif m.kind == "declared" and last - w <= m.unit <= new + w:
            kinds.add("declared")
    return sorted(kinds)


def judge(ir: IR, params: Params | None = None) -> Verdict:
    """对统一 IR 执行接缝判定。"""
    p = params or Params()
    errs = ir.validate()
    if errs:
        raise ValueError("IR 非法：" + "; ".join(errs))

    all_entries: list[Entry] = []
    track_verdicts: list[TrackVerdict] = []

    for t in ir.tracks:
        smp = sorted(t.samples, key=lambda s: s.unit)
        if len(smp) < 2:
            track_verdicts.append(TrackVerdict(t.name, 0, 0, 0.0, False))
            continue
        entries = restarts = 0
        for prev, nxt in zip(smp, smp[1:]):
            gap = nxt.unit - prev.unit - 1
            # 乐谱：静默 ≥ gap_min 才算一次「进入」；文本/代码：相邻块边界即进入点。
            if not (p.entry_on_adjacent or gap >= p.gap_min):
                continue
            entries += 1
            jmp = distance(t.kind, prev.value, nxt.value, t.scale)
            claim = _claimed(ir, t, prev.unit, nxt.unit, p.claim_window)
            # 跨块只是「知道这里换了生成调用」，不是认领 —— 块边界恰是接缝高发处。
            # 真正的认领必须来自产物自身：收束词/连接词/结构声明。
            cross = ir.block_of(prev.unit) != ir.block_of(nxt.unit)
            restart = bool(jmp > p.jump_max and not claim)
            if restart:
                restarts += 1
            all_entries.append(Entry(
                track=t.name, last_unit=prev.unit, new_unit=nxt.unit,
                gap=gap, jump=round(jmp, 4), block_cross=cross,
                claim=claim, restart=restart,
            ))
        rate = restarts / entries if entries else 0.0
        track_verdicts.append(TrackVerdict(
            t.name, entries, restarts, round(rate, 4),
            entries > 0 and rate > p.max_restart,
        ))

    total_entries = sum(e.entries for e in track_verdicts)
    total_restarts = sum(e.restarts for e in track_verdicts)
    rate = total_restarts / total_entries if total_entries else 0.0
    any_seam = any(t.seam for t in track_verdicts)
    # 整轨重启率优先；单轨触发降级为 warn（避免一条噪声轨毁掉整体判定）
    if rate > p.max_restart or (any_seam and rate > p.max_restart * 0.6):
        level = "fail"
    elif any_seam or rate > p.max_restart * 0.5:
        level = "warn"
    else:
        level = "pass"
    return Verdict(
        ok=level == "pass", level=level, restart_rate=rate,
        tracks=track_verdicts, entries=all_entries, params=p.to_dict(),
    )
