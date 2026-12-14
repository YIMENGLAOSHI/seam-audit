"""端到端演示：一键复现全部验证证据。

运行：python demo.py
输出：D:/seam-audit/artifacts/demo_report.md（含逐项判定与证据）
"""
from __future__ import annotations

import subprocess, sys
from pathlib import Path

ROOT = Path(__file__).parent
ART = ROOT / "artifacts"
ART.mkdir(exist_ok=True)
PY = sys.executable

# (名称, 命令, 期望退出码 0=pass / 1=flagged)
CASES = [
    ("自检：7 个可证伪对照", [PY, "-m", "seam_audit.cli", "selftest"], 0),
    ("长文·接缝版（应判 fail）", [PY, "-m", "seam_audit.cli", "audit",
        "examples/seamed_article.txt", "--adapter", "article", "--jump-max", "0.55"], 1),
    ("长文·气口版（应判 pass）", [PY, "-m", "seam_audit.cli", "audit",
        "examples/breathing_article.txt", "--adapter", "article", "--jump-max", "0.55"], 0),
    ("乐谱·无准备大跳（应判 fail）", [PY, "-m", "seam_audit.cli", "audit",
        "examples/score_seam.txt", "--adapter", "music", "--gap-min", "0",
        "--jump-max", "0.3", "--max-restart", "0.3"], 1),
    ("乐谱·渐弱收束气口（应判 pass）", [PY, "-m", "seam_audit.cli", "audit",
        "examples/score_breath.txt", "--adapter", "music", "--gap-min", "0",
        "--jump-max", "0.3", "--max-restart", "0.3"], 0),
]


def main() -> int:
    lines = ["# seam-audit 端到端演示报告", ""]
    ok = 0
    for name, cmd, expect in CASES:
        r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
        actual_ok = (r.returncode == expect)
        ok += actual_ok
        lines += [f"## {name}", "",
                  f"- 命令：`{' '.join(cmd[1:])}`",
                  f"- 期望退出码 {expect} · 实际 {r.returncode} · **{'✓ 通过' if actual_ok else '✗ 失败'}**",
                  "", "```text", r.stdout.strip() or "(无输出)", "```", ""]
    lines += [f"---", "", f"**{ok}/{len(CASES)} 项通过**", ""]
    out = ART / "demo_report.md"
    out.write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))
    print(f"\n报告写入 {out}")
    return 0 if ok == len(CASES) else 1


if __name__ == "__main__":
    raise SystemExit(main())
