"""长文适配器：面向 RAG / 多 Agent 协作写作的「章节-段落」两级切分。

这是 seam-audit 的主力场景：多个 agent 各写一段再拼，接缝高发。
信号轨迹用段落的主题词集合；认领靠小标题、段首连接词、段末小结。
"""
from __future__ import annotations

from . import text as _text
from ..ir import IR


def parse(md: str, *, block_sep: str | None = None) -> IR:
    ir = _text.parse(md, unit="paragraph", block_sep=block_sep)
    ir.domain = "article"
    ir.provenance["adapter"] = "article"
    return ir
