"""seam-audit 命令行入口。"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import __version__
from .ir import IR
from .judge import Params, judge
from .adapters import get
from . import report
from .selftest import run_selftest


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog="seam-audit",
        description="通用接缝审计器：把「分块生成再拼接」的接缝变成可数判据。")
    ap.add_argument("--version", action="version", version=f"seam-audit {__version__}")
    sub = ap.add_subparsers(dest="cmd")

    a = sub.add_parser("audit", help="审计一个产物")
    a.add_argument("path", help="产物文件（文本/代码/乐谱）")
    a.add_argument("--adapter", default="article",
                   help="适配器：article | text | code | music（默认 article）")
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
                   help="相邻采样也算进入点（文本/代码默认开启，乐谱关闭）")

    sub.add_parser("selftest", help="运行可证伪自检（无需外部文件）")
    return ap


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

    path = Path(args.path)
    if not path.exists():
        print(f"文件不存在：{path}", file=sys.stderr)
        return 2
    adapter = get(args.adapter)
    kwargs = {"block_sep": args.block_sep}
    if args.adapter == "text":
        kwargs["unit"] = args.unit
    if args.adapter == "music":
        kwargs["voice"] = args.voice
    ir = adapter.parse(path.read_text(encoding="utf-8", errors="replace"), **kwargs)
    adjacent = args.adjacent or args.adapter in ("article", "text", "code")
    params = Params(gap_min=args.gap_min, jump_max=args.jump_max,
                    max_restart=args.max_restart, entry_on_adjacent=adjacent)
    v = judge(ir, params)
    if args.format == "json":
        text = report.render_json(ir, v)
    elif args.format == "markdown":
        text = report.render_markdown(ir, v)
    else:
        text = report.render_terminal(ir, v)
    if args.out:
        Path(args.out).write_text(text + "\n", encoding="utf-8")
        print(f"报告已写入 {args.out}")
        print(report.render_terminal(ir, v))
    else:
        print(text)
    return 0 if v.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
