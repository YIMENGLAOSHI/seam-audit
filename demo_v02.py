"""v0.2 端到端演示：多 Agent 块 → 接缝判定 → 复现胶囊 → 换目录 replay。

运行：python demo_v02.py
输出：artifacts/demo_v02_report.md
"""
from __future__ import annotations

import json
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from seam_audit.blocks import parse_blocks
from seam_audit.judge import Params, judge
from seam_audit import report, __version__
from seam_audit import capsule_bridge as cb

ROOT = Path(__file__).resolve().parent
ART = ROOT / "artifacts"
ART.mkdir(exist_ok=True)
EX = ROOT / "examples"
P = Params(gap_min=4, jump_max=0.55, max_restart=0.4, entry_on_adjacent=True)

CHECKS: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str = "") -> bool:
    CHECKS.append((name, bool(ok), detail))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f" — {detail}" if detail else ""))
    return bool(ok)


def _digest(ir) -> str:
    return report.render_json(ir, judge(ir, P))


def main() -> int:
    print(f"seam-audit v{__version__} · v0.2 演示\n")

    # 1. 多块接缝 vs 气口
    seam = parse_blocks(EX / "blocks_seamed", "auto")
    breath = parse_blocks(EX / "blocks_breathing", "auto")
    vs, vb = judge(seam, P), judge(breath, P)
    check("多块·有接缝判 FAIL", vs.level == "fail",
          f"重启率 {vs.restart_rate:.0%} · {seam.n_units()} 单位 / {len(set(u.block for u in seam.units))} 块")
    check("多块·有认领判 PASS", vb.level == "pass",
          f"重启率 {vb.restart_rate:.0%} · {breath.n_units()} 单位 / {len(set(u.block for u in breath.units))} 块")

    # 2. 块哈希进报告：改一个字，报告必变
    with tempfile.TemporaryDirectory() as td:
        d = Path(td) / "blocks"
        shutil.copytree(EX / "blocks_breathing", d)
        before = _digest(parse_blocks(d, "auto"))
        p = d / "agent_02.md"
        p.write_text(p.read_text(encoding="utf-8") + "\n补一句无关的话。\n", encoding="utf-8")
        after = _digest(parse_blocks(d, "auto"))
        check("块改动改变报告哈希", before != after,
              f"{before[:32]}… → {after[:32]}…")

    # 3. 胶囊闭环
    try:
        cb.capsule_root()
    except Exception as e:
        check("胶囊可用", False, str(e))
        return _finish()

    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        cap = td / "breathing.capsule"
        res = cb.seal(blocks_dir=EX / "blocks_breathing", out=cap,
                      adapter="auto", params=P)
        check("封囊后完整性校验", res["verify"]["ok"],
              f"{res['verify']['checked']} 文件 · 缺口 {res['verify']['gaps'] or '无'}")
        recipe = json.loads((Path(res["artifact_dir"]) / "recipe.json").read_text(encoding="utf-8"))
        check("配方无绝对路径", "{{OUT}}" in " ".join(recipe["argv"])
              and str(td).replace("\\", "/") not in " ".join(recipe["argv"]).replace("\\", "/"))

        rp = cb.replay(cap, td / "replay")
        check("换目录 replay 逐字节一致", bool(rp.get("ok")),
              f"签名 {rp.get('signatureChecked')} · 不一致 {rp.get('mismatches') or '无'}")

        bad = td / "tampered.capsule"
        with zipfile.ZipFile(cap) as zin, zipfile.ZipFile(bad, "w") as zout:
            for item in zin.infolist():
                data = zin.read(item.filename)
                if item.filename.endswith("seam_report.json"):
                    data = data.replace(b'"level": "pass"', b'"level": "fail"')
                zout.writestr(item, data)
        v = cb.verify(bad)
        check("胶囊篡改被拦截", not v["ok"] and bool(v["mismatch"]),
              f"不匹配 {len(v['mismatch'])} 个文件")

    return _finish()


def _finish() -> int:
    ok = sum(1 for _, x, _ in CHECKS if x)
    lines = ["# seam-audit v0.2 端到端演示", "",
             f"- 工具版本：v{__version__}",
             "- 链路：多 Agent 块 → 接缝判定 → 报告封囊 → 换目录 replay", "",
             "| 检查 | 结果 | 细节 |", "|---|:---:|---|"]
    for name, passed, detail in CHECKS:
        lines.append(f"| {name} | {'PASS' if passed else 'FAIL'} | {detail} |")
    lines += ["", f"**{ok}/{len(CHECKS)} 通过**", "",
              "## 边界", "",
              "本演示证明的是**结构可复现**：报告由块与参数唯一决定，篡改任一环节都会被哈希发现。"
              "它不证明内容正确，也不证明认领标记一定是真气口。", ""]
    out = ART / "demo_v02_report.md"
    out.write_text("\n".join(lines), encoding="utf-8")
    print(f"\n{ok}/{len(CHECKS)} 通过 · 报告写入 {out}")
    return 0 if ok == len(CHECKS) else 1


if __name__ == "__main__":
    raise SystemExit(main())
