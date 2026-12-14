"""接缝审计 → AI 产物复现胶囊（可选依赖 ai-capsule）。

设计要点：

  1. **单一事实源**：封囊时不接收「已经算好的报告」，而是从块目录重新
     解析、重新判定、重新出报告。报告与判定器永远同源。
  2. **确定性配方**：argv 里的路径全部写成 ``{{OUT}}``，不落绝对路径；
     adapter 在封囊时解析成具体值；参数写死在 argv 里。
  3. **块即参数**：块文件用 ``param_globs=['blocks/*']`` 登记，胶囊 replay
     时会先把它们还原到 ``{{OUT}}/blocks``，再跑命令。任何一块被改，
     报告哈希必变。
  4. **依赖可缺失**：没装 ai-capsule 时只影响封囊，审计本身照常工作。

命令行 ``python -m seam_audit.capsule_bridge regenerate`` 是给胶囊 replay
调用的内部入口，不依赖 ai-capsule（import 是惰性的）。
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from pathlib import Path
from typing import Any

from .blocks import parse_blocks, infer_adapter, load
from .ir import IR
from .judge import Params, judge
from . import report
from . import __version__

SEAM_ROOT = Path(__file__).resolve().parents[1]
CAPSULE_ENV = "AI_CAPSULE_ROOT"


# --------------------------------------------------------------------------- 定位依赖

def capsule_root(explicit: str | Path | None = None) -> Path:
    """按 显式参数 → 环境变量 → 同级目录 的顺序定位 ai-capsule 仓库根。"""
    candidates: list[Path] = []
    if explicit:
        candidates.append(Path(explicit))
    if os.environ.get(CAPSULE_ENV):
        candidates.append(Path(os.environ[CAPSULE_ENV]))
    candidates.append(SEAM_ROOT.parent / "ai-capsule")
    for c in candidates:
        if (c / "capsule" / "core.py").is_file():
            return c.resolve()
    raise RuntimeError(
        "找不到 ai-capsule。请设置环境变量 AI_CAPSULE_ROOT 指向其仓库根，"
        "或把 ai-capsule 放在 seam-audit 同级目录。"
    )


def load_capsule(explicit: str | Path | None = None):
    """导入 ai-capsule 的 ``capsule`` 包（惰性，审计路径不需要它）。"""
    root = capsule_root(explicit)
    sp = str(root)
    if sp not in sys.path:
        sys.path.insert(0, sp)
    import capsule  # type: ignore
    if not str(Path(capsule.__file__).resolve()).startswith(str(root)):
        raise RuntimeError(f"导入到了别处的 capsule 包：{capsule.__file__}")
    return capsule


# --------------------------------------------------------------------------- 重放入口

def _write_reports(ir: IR, out: Path) -> dict[str, Path]:
    """出两份报告。两份都进签名，确保 replay 逐字节一致。"""
    from .judge import judge as _judge  # 局部导入，保持本模块可被 -m 执行
    v = _judge(ir)
    out.mkdir(parents=True, exist_ok=True)
    paths = {}
    for name, text in (
        ("seam_report.json", report.render_json(ir, v)),
        ("seam_report.md", report.render_markdown(ir, v)),
    ):
        p = out / name
        p.write_text(text.rstrip("\n") + "\n", encoding="utf-8", newline="\n")
        paths[name] = p
    return paths


def regenerate(*, blocks: str | Path, out: str | Path, adapter: str = "article",
               pattern: str = "*", gap_min: int = 4, jump_max: float = 0.60,
               max_restart: float = 0.45, adjacent: bool = False) -> dict[str, Any]:
    """从块目录重新生成报告 —— seal 与胶囊 replay 共用的唯一路径。"""
    ir = parse_blocks(blocks, adapter, pattern=pattern)
    p = Params(gap_min=gap_min, jump_max=jump_max,
               max_restart=max_restart, entry_on_adjacent=adjacent)
    v = judge(ir, p)
    paths = _write_reports(ir, Path(out))
    return {"level": v.level, "restart_rate": v.restart_rate,
            "reports": {k: str(v) for k, v in paths.items()}}


# --------------------------------------------------------------------------- 封囊

def make_recipe(*, adapter: str, pattern: str, params: Params,
                adjacent: bool) -> dict[str, Any]:
    """构造确定性配方。所有路径用 {{OUT}}，不落绝对路径。"""
    argv = [
        "python", "-m", "seam_audit.capsule_bridge", "regenerate",
        "--blocks", "{{OUT}}/blocks",
        "--adapter", adapter,
        "--pattern", pattern,
        "--gap-min", str(params.gap_min),
        "--jump-max", str(params.jump_max),
        "--max-restart", str(params.max_restart),
        "--out", "{{OUT}}",
    ]
    if adjacent or params.entry_on_adjacent:
        argv.append("--adjacent")
    return {
        "source": "explicit",
        "argv": argv,
        "cwd": ".",
        "notes": f"seam-audit v{__version__} 确定性审计；块由胶囊参数还原到 {{{{OUT}}}}/blocks",
        "capturedAt": None,
    }


def seal(*, blocks_dir: str | Path, out: str | Path,
         adapter: str = "auto", pattern: str = "*",
         params: Params | None = None, adjacent: bool | None = None,
         artifact_dir: str | Path | None = None,
         capsule_root_dir: str | Path | None = None,
         root: str | Path | None = None) -> dict[str, Any]:
    """审计块目录并把报告封成复现胶囊。

    返回 ``{capsule, artifact_dir, level, restart_rate, verify}``。
    """
    blocks_dir = Path(blocks_dir).resolve()
    out = Path(out).resolve()
    p = params or Params()
    if adjacent is not None:
        p = Params(**{**p.to_dict(), "entry_on_adjacent": adjacent})

    blocks = load(blocks_dir, pattern)
    if not blocks:
        raise ValueError(f"块目录里没有文件：{blocks_dir}")
    concrete_adapter = infer_adapter(blocks) if adapter == "auto" else adapter

    if artifact_dir is None:
        artifact_dir = out.parent / (out.stem + ".artifacts")
    artifact_dir = Path(artifact_dir).resolve()
    if artifact_dir.exists():
        shutil.rmtree(artifact_dir)
    (artifact_dir / "blocks").mkdir(parents=True, exist_ok=True)
    for b in blocks:
        shutil.copyfile(b.path, artifact_dir / "blocks" / b.name)

    res = regenerate(blocks=artifact_dir / "blocks", out=artifact_dir,
                     adapter=concrete_adapter, pattern=pattern,
                     gap_min=p.gap_min, jump_max=p.jump_max,
                     max_restart=p.max_restart,
                     adjacent=p.entry_on_adjacent)

    recipe = make_recipe(adapter=concrete_adapter, pattern=pattern,
                         params=p, adjacent=p.entry_on_adjacent)
    (artifact_dir / "recipe.json").write_text(
        json.dumps(recipe, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8", newline="\n")

    cap = load_capsule(capsule_root_dir)
    repo_root = Path(root).resolve() if root else SEAM_ROOT
    cap.pack(
        artifact_dir, out, root=repo_root,
        subject=f"seam-audit {res['level']} · {concrete_adapter} · {len(blocks)} blocks",
        recipe=recipe,
        signature=["seam_report.json", "seam_report.md"],
        param_globs=["blocks/*"],
    )
    v = cap.verify(out, root=repo_root)
    return {
        "capsule": str(out), "artifact_dir": str(artifact_dir),
        "adapter": concrete_adapter, "level": res["level"],
        "restart_rate": res["restart_rate"], "verify": v,
    }


def verify(capsule: str | Path, *, root: str | Path | None = None,
           capsule_root_dir: str | Path | None = None) -> dict[str, Any]:
    cap = load_capsule(capsule_root_dir)
    return cap.verify(Path(capsule), root=Path(root).resolve() if root else SEAM_ROOT)


def replay(capsule: str | Path, work_dir: str | Path, *,
           root: str | Path | None = None,
           capsule_root_dir: str | Path | None = None) -> dict[str, Any]:
    cap = load_capsule(capsule_root_dir)
    return cap.replay(Path(capsule), Path(work_dir),
                      root=Path(root).resolve() if root else SEAM_ROOT)


# --------------------------------------------------------------------------- CLI（供 replay 调用）

def _main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="seam_audit.capsule_bridge")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("regenerate", help="从块目录重新生成报告（胶囊 replay 用）")
    r.add_argument("--blocks", required=True)
    r.add_argument("--out", required=True)
    r.add_argument("--adapter", default="article")
    r.add_argument("--pattern", default="*")
    r.add_argument("--gap-min", type=int, default=4)
    r.add_argument("--jump-max", type=float, default=0.60)
    r.add_argument("--max-restart", type=float, default=0.45)
    r.add_argument("--adjacent", action="store_true")
    a = ap.parse_args(argv)
    if a.cmd == "regenerate":
        res = regenerate(
            blocks=a.blocks, out=a.out, adapter=a.adapter, pattern=a.pattern,
            gap_min=a.gap_min, jump_max=a.jump_max,
            max_restart=a.max_restart, adjacent=a.adjacent,
        )
        print(f"[{res['level'].upper()}] 重启率 {res['restart_rate']:.0%}")
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(_main())
