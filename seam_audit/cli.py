"""seam-audit 命令行入口。"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import __version__
from .ir import IR
from .judge import Params, judge
from .adapters import get
from .blocks import parse_blocks
from . import report
from .selftest import run_selftest


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog="seam-audit",
        description="通用接缝审计器：把「分块生成再拼接」的接缝变成可数判据。")
    ap.add_argument("--version", action="version", version=f"seam-audit {__version__}")
    sub = ap.add_subparsers(dest="cmd")

    a = sub.add_parser("audit", help="审计一个产物（单文件或多 Agent 块目录）")
    a.add_argument("path", nargs="?", help="产物文件（与 --blocks 二选一）")
    a.add_argument("--blocks", help="多 Agent 块目录（每文件算一次生成调用）")
    a.add_argument("--glob", default="*", help="块文件匹配模式（默认 *，递归）")
    a.add_argument("--adapter", default=None,
                   help="适配器：auto | article | text | code | music"
                        "（默认：单文件 article；块目录 auto）")
    a.add_argument("--format", default="terminal", choices=["terminal", "json", "markdown"])
    a.add_argument("--out", help="写出报告到文件")
    a.add_argument("--block-sep", help="块分隔符（正则转义的字面量），标记生成块边界")
    a.add_argument("--unit", default="paragraph", choices=["paragraph", "sentence"],
                   help="text/article 的生成单位（默认 paragraph）")
    a.add_argument("--voice", default="rh", help="music 适配器取哪个声部")
    a.add_argument("--gap-min", type=int, default=4)
    a.add_argument("--jump-max", type=float, default=0.60)
    a.add_argument("--max-restart", type=float, default=0.45)
    a.add_argument("--adjacent", action="store_true",
                   help="相邻采样也算进入点（文本/代码/块目录默认开启，乐谱关闭）")
    a.add_argument("--capsule", help="把审计与报告封成可复现胶囊（需 ai-capsule）")
    a.add_argument("--capsule-root", help="ai-capsule 仓库根（也可设 AI_CAPSULE_ROOT）")

    sub.add_parser("selftest", help="运行可证伪自检（无需外部文件）")
    return ap


def _effective_adapter(args) -> str:
    if args.adapter:
        return args.adapter
    return "auto" if args.blocks else "article"


def _parse_ir(args, adapter_name: str, path: Path | None) -> IR:
    common = dict(block_sep=args.block_sep, unit=args.unit, voice=args.voice)
    if args.blocks:
        return parse_blocks(args.blocks, adapter_name, pattern=args.glob, **common)
    module = get(adapter_name)
    kwargs: dict[str, object] = {"block_sep": args.block_sep}
    if adapter_name == "text":
        kwargs["unit"] = args.unit
    if adapter_name == "music":
        kwargs["voice"] = args.voice
    return module.parse(path.read_text(encoding="utf-8", errors="replace"), **kwargs)


def _params(args, adapter_name: str) -> Params:
    adjacent = args.adjacent or adapter_name in ("article", "text", "code") or bool(args.blocks)
    return Params(gap_min=args.gap_min, jump_max=args.jump_max,
                  max_restart=args.max_restart, entry_on_adjacent=adjacent)


def _emit(ir: IR, v, args) -> None:
    if args.format == "json":
        text = report.render_json(ir, v)
    elif args.format == "markdown":
        text = report.render_markdown(ir, v)
    else:
        text = report.render_terminal(ir, v)
    if args.out:
        Path(args.out).write_text(text.rstrip("\n") + "\n", encoding="utf-8", newline="\n")
        print(f"报告已写入 {args.out}")
        print(report.render_terminal(ir, v))
    else:
        print(text)


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    if args.cmd == "selftest":
        results = run_selftest()
        for name, ok, detail in results:
            print(f"[{'PASS' if ok else 'FAIL'}] {name}: {detail}")
        bad = [r for r in results if not r[1]]
        print(f"\n{len(results) - len(bad)}/{len(results)} 通过")
        return 1 if bad else 0
    if args.cmd != "audit":
        build_parser().print_help()
        return 0

    if not args.path and not args.blocks:
        print("需要产物文件或 --blocks 块目录", file=sys.stderr)
        return 2
    if args.path and args.blocks:
        print("path 与 --blocks 只能给一个", file=sys.stderr)
        return 2
    path = Path(args.path) if args.path else None
    if path is not None and not path.exists():
        print(f"文件不存在：{path}", file=sys.stderr)
        return 2

    adapter_name = _effective_adapter(args)
    params = _params(args, adapter_name)

    if args.capsule:
        if not args.blocks:
            print("--capsule 目前只支持 --blocks 模式", file=sys.stderr)
            return 2
        from .capsule_bridge import seal
        res = seal(blocks_dir=args.blocks, out=args.capsule, adapter=adapter_name,
                   pattern=args.glob, params=params, adjacent=params.entry_on_adjacent,
                   capsule_root_dir=args.capsule_root)
        v = res["verify"]
        print(f"胶囊已封存：{res['capsule']}")
        print(f"  subject：{v.get('subject')}")
        print(f"  校验：{'OK' if v.get('ok') else 'FAIL'} · 文件 {v.get('checked')} · "
              f"缺口 {v.get('gaps') or '无'}")
        print(f"  判定：{res['level'].upper()} · 重启率 {res['restart_rate']:.0%}")
        print(f"  产物目录：{res['artifact_dir']}")
        return 0 if res["level"] == "pass" else 1

    ir = _parse_ir(args, adapter_name, path)
    v = judge(ir, params)
    _emit(ir, v, args)
    return 0 if v.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
