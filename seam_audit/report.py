"""判据报告：可机读 JSON + 可人读 Markdown/终端。

报告只陈述判定器给出的结论，不添加领域解释 —— 避免「看着不对」式的
主观判断混入可证伪的判据。每条告警带 unit 区间与证据，可回溯到原文。
"""
from __future__ import annotations

import json
from .ir import IR
from .judge import Verdict


def render_json(ir: IR, v: Verdict) -> str:
    obj = {
        "tool": "seam-audit",
        "domain": ir.domain,
        "provenance": ir.provenance,
        "verdict": v.to_dict(),
        "units": [{"index": u.index, "block": u.block, "label": u.label} for u in ir.units],
    }
    return json.dumps(obj, ensure_ascii=False, indent=2)


def render_markdown(ir: IR, v: Verdict) -> str:
    icon = {"pass": "PASS", "warn": "WARN", "fail": "FAIL"}[v.level]
    out = [
        f"# 接缝审计报告 · `{ir.domain}`",
        "",
        f"- 判定：**{icon}**",
        f"- 重启率：**{v.restart_rate:.0%}**（阈值 {v.params['max_restart']:.0%}）",
        f"- 单位数：{ir.n_units()} · 生成块：{len(set(u.block for u in ir.units))}",
        "",
        "## 分轨判定",
        "",
        "| 信号轨 | 进入次数 | 重启 | 重启率 | 接缝 |",
        "|---|---:|---:|---:|:---:|",
    ]
    for t in v.tracks:
        out.append(f"| {t.track} | {t.entries} | {t.restarts} | {t.rate:.0%} | "
                   f"{'是' if t.seam else '否'} |")
    out += ["", "## 证据锚点", ""]
    if not v.entries:
        out.append("（无静默后进入 —— 产物连续，无接缝可判）")
    else:
        out.append("| 信号轨 | 断点 (unit) | 静默 | 跳变 | 跨块 | 认领 | 判定 |")
        out.append("|---|---|---:|---:|:---:|---|:---:|")
        for e in v.entries:
            out.append(f"| {e.track} | {e.last_unit}→{e.new_unit} | {e.gap} | "
                       f"{e.jump:.2f} | {'是' if e.block_cross else '否'} | "
                       f"{','.join(e.claim) or '—'} | {'重启·接缝' if e.restart else '气口'} |")
    out += ["", "## 边界", "",
            "本工具判定的是**结构接缝**：静默后的无认领跳变。它不判定内容真伪，"
            "也不替代领域专家；`warn` 表示需人工复核，`fail` 表示重启率越阈。", ""]
    return "\n".join(out)


def render_terminal(ir: IR, v: Verdict) -> str:
    icon = {"pass": "[PASS]", "warn": "[WARN]", "fail": "[FAIL]"}[v.level]
    lines = [f"{icon} {ir.domain} · 重启率 {v.restart_rate:.0%} · "
             f"单位 {ir.n_units()} · 块 {len(set(u.block for u in ir.units))}"]
    for t in v.tracks:
        lines.append(f"  {t.track:<12} 进入 {t.entries:>3} · 重启 {t.restarts:>3} · "
                     f"{t.rate:.0%} {'<== 接缝' if t.seam else ''}")
    bad = [e for e in v.entries if e.restart]
    if bad:
        lines.append("  接缝证据：")
        for e in bad[:8]:
            lines.append(f"    {e.track} unit {e.last_unit}→{e.new_unit} "
                         f"静默{e.gap} 跳变{e.jump:.2f} 跨块={'Y' if e.block_cross else 'N'} 认领={','.join(e.claim) or '无'}")
    return "\n".join(lines)
