"""代码适配器：以「函数 / 类 / 顶层块」为生成单位。

信号轨迹：
  * SYMBOLS —— 该块引用的标识符集合（Jaccard）
  * COMPLEXITY —— 该块的行数/分支数（numeric）
认领标记：
  * declared —— docstring、明确的函数命名、分节注释
  * prepare/respond —— 结尾 return / 开头 guard、参数校验
"""
from __future__ import annotations

import re
from ..ir import IR, Unit, Track, Sample, Mark

DEF = re.compile(r"^\s*(async\s+def|def|class)\s+([A-Za-z_]\w*)")
SECTION = re.compile(r"^\s*#+\s*(=|-){3,}|^\s*#{1,3}\s")


def parse(text: str, *, block_sep: str | None = None) -> IR:
    blocks = re.split(re.escape(block_sep), text) if block_sep else []
    if not blocks:
        # 按顶层 def/class 切；块前的导入/注释并入第一块
        lines = text.splitlines()
        blocks, cur = [], []
        cur_is_def = False
        for ln in lines:
            if not ln.strip():
                cur.append(ln)
                continue
            is_def = bool(DEF.match(ln))
            # 顶层新单元：def/class 开始，或从函数块切到裸脚本语句
            top_stmt = ln and not ln[0].isspace() and not ln.strip().startswith("#")
            new_block = is_def or (top_stmt and cur_is_def and not is_def)
            if new_block and cur and any(x.strip() for x in cur):
                blocks.append("\n".join(cur)); cur = [ln]
            else:
                cur.append(ln)
            if is_def:
                cur_is_def = True
            elif top_stmt and not new_block:
                cur_is_def = False
        if cur and any(x.strip() for x in cur):
            blocks.append("\n".join(cur))

    ir = IR(domain="code", provenance={"blocks": len(blocks)})
    sym_t = Track(name="SYMBOLS", kind="set")
    cx_t = Track(name="COMPLEXITY", kind="numeric", scale=50.0)
    for bi, b in enumerate(blocks):
        lines = [l for l in b.splitlines() if l.strip()]
        if not lines:
            continue
        idx = len(ir.units)
        m = DEF.match(lines[0])
        label = m.group(2) if m else lines[0].strip()[:40]
        ir.units.append(Unit(index=idx, block=bi, label=label, text=b))
        syms = set(re.findall(r"\b[A-Za-z_]\w{2,}\b", b)) - {
            "def", "class", "return", "self", "import", "from", "None", "True", "False"}
        sym_t.samples.append(Sample(unit=idx, value=syms))
        branches = len(re.findall(r"\b(if|for|while|try|except|with)\b", b))
        cx_t.samples.append(Sample(unit=idx, value=float(branches + len(lines) / 10)))
        # 认领
        if '"""' in b or "'''" in b or SECTION.search(b):
            ir.marks.append(Mark(unit=idx, kind="declared", detail="docstring/分节注释"))
        if re.search(r"^\s*return\b", b, re.M):
            ir.marks.append(Mark(unit=idx, kind="prepare", detail="显式返回收束"))
        if re.search(r"^\s*(if\s+not|assert|raise)\b", b, re.M):
            ir.marks.append(Mark(unit=idx, kind="respond", detail="入口守卫"))
    ir.tracks = [t for t in (sym_t, cx_t) if t.samples]
    return ir
