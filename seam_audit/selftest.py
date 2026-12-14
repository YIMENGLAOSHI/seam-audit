"""可证伪自检：构造已知答案的样例，验证判定器不是「什么都说接缝」。

五个对照：
  1. 连续产物（无静默）→ 必须 pass，零进入
  2. 真接缝（长静默 + 主题突变 + 无认领）→ 必须 fail
  3. 真气口（同样断开，但有段末收束 + 段首连接词）→ 必须 pass
  4. 结构声明（标题分节）能把断开解释为有意 → 不判接缝
  5. 跨块并不自动等于接缝：主题延续的跨块应通过

任何一条不成立，工具就不可信 —— 这是它的可证伪门禁。
"""
from __future__ import annotations

from .ir import IR, Unit, Track, Sample, Mark
from .judge import Params, judge


def _make(samples: list[tuple[int, object]], marks=None, kind="set", blocks=None) -> IR:
    n = max(u for u, _ in samples) + 1
    ir = IR(domain="selftest")
    blocks = blocks or {}
    for i in range(n):
        ir.units.append(Unit(index=i, block=blocks.get(i, 0), label=str(i)))
    t = Track(name="SIG", kind=kind)
    for u, val in samples:
        t.samples.append(Sample(unit=u, value=val))
    ir.tracks.append(t)
    for m in marks or []:
        ir.marks.append(Mark(unit=m[0], kind=m[1], detail=m[2] if len(m) > 2 else ""))
    return ir


def run_selftest() -> list[tuple[str, bool, str]]:
    r: list[tuple[str, bool, str]] = []
    P = Params()

    # 1. 连续：每个 unit 都有采样 → 无「静默后进入」
    ir = _make([(i, {f"w{i}"}) for i in range(10)])
    v = judge(ir, P)
    r.append(("连续产物不误报", v.level == "pass" and len(v.entries) == 0,
              f"level={v.level} entries={len(v.entries)}"))

    # 2. 真接缝：三段主题，段间各静默 5 单位，无认领
    ir = _make([(0, {"alpha", "beta"}), (6, {"gamma", "delta"}), (12, {"omega", "sigma"})])
    v = judge(ir, P)
    r.append(("真接缝被抓出", v.level == "fail" and v.restart_rate == 1.0,
              f"level={v.level} rate={v.restart_rate:.0%}"))

    # 3. 真气口：同样的断开，但每次都有段末收束 + 段首连接词
    ir = _make(
        [(0, {"alpha", "beta"}), (6, {"gamma", "delta"}), (12, {"omega", "sigma"})],
        marks=[(0, "prepare"), (6, "respond"), (6, "prepare"), (12, "respond")])
    v = judge(ir, P)
    r.append(("真气口不误报", v.level == "pass" and all(not e.restart for e in v.entries),
              f"level={v.level} rate={v.restart_rate:.0%} claims="
              f"{[e.claim for e in v.entries]}"))

    # 4. 结构声明：标题分节解释了断开
    ir = _make([(0, {"alpha"}), (6, {"gamma"})], marks=[(6, "declared")])
    v = judge(ir, P)
    r.append(("结构声明豁免", all(not e.restart for e in v.entries),
              f"claims={[e.claim for e in v.entries]}"))

    # 5. 跨块但主题延续：不判接缝（jump 小，不是 block_cross 自动豁免）
    ir = _make([(0, {"alpha", "beta"}), (6, {"alpha", "beta"})],
               blocks={0: 0, 6: 1})
    v = judge(ir, P)
    r.append(("跨块延续不误报", all(not e.restart for e in v.entries),
              f"entries={[(e.block_cross, e.jump, e.claim) for e in v.entries]}"))

    # 5b. 跨块 + 主题突变 + 无认领 = 高发接缝，必须抓出（块边界不自动豁免）
    ir = _make([(0, {"alpha", "beta"}), (6, {"gamma", "delta"})],
               blocks={0: 0, 6: 1})
    v = judge(ir, P)
    r.append(("跨块突变必须抓", all(e.restart for e in v.entries),
              f"entries={[(e.block_cross, e.jump, e.claim, e.restart) for e in v.entries]}"))

    # 6. 跳变阈值：静默够长但主题几乎不变 → 不是重启
    ir = _make([(0, {"alpha", "beta"}), (6, {"alpha", "beta", "beta2"})])
    v = judge(ir, P)
    r.append(("低跳变不判重启", all(not e.restart for e in v.entries),
              f"jump={[e.jump for e in v.entries]}"))

    return r
