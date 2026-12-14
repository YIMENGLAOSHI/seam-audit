"""文本适配器：以「段落 / 句子」为生成单位，主题词与实体为信号轨迹。

认领标记来自两类：
  * 收束 prepare —— 段末的小结/转折词："总之""综上""但是""然而" / "however, in sum"
  * 续接 respond —— 段首的连接词："于是""接下来""与此相对" / "meanwhile, next, therefore"
  * 结构声明 declared —— Markdown 标题、编号小节，明确告诉读者「这里换题是有意的」
"""
from __future__ import annotations

import re
from ..ir import IR, Unit, Track, Sample, Mark

CLOSE = ("总之", "综上", "总的", "最后", "因此", "然而", "但是", "不过",
         "in sum", "in short", "however", "therefore", "thus", "overall")
OPEN = ("于是", "接下来", "首先", "其次", "与此", "相对", "另外", "换言",
        "meanwhile", "next", "then", "therefore", "thus", "by contrast", "now,")
HEAD = re.compile(r"^\s{0,3}#{1,6}\s+")
NUMHEAD = re.compile(r"^\s*\d+[.、)]\s")
STOP = set("的 了 和 是 在 有 也 都 就 而 及 与 或 一个 一种 我们 他们 这 那 之 其 为 以 不".split())


def _words(s: str) -> set[str]:
    cn = re.findall(r"[\u4e00-\u9fff]{2,4}", s)
    en = [w.lower() for w in re.findall(r"[A-Za-z][A-Za-z_-]{2,}", s)]
    return {w for w in cn + en if w not in STOP}


def parse(text: str, *, unit: str = "paragraph", block_sep: str | None = None) -> IR:
    """unit=paragraph 按空行切；unit=sentence 按句号切。
    block_sep 给定时（如 '\\n=== BLOCK ===\\n'），按块切并在块首单位打 declared。
    """
    blocks = re.split(re.escape(block_sep), text) if block_sep else [text]
    ir = IR(domain="text", provenance={"unit": unit, "blocks": len(blocks)})
    idx = 0
    for bi, btext in enumerate(blocks):
        if unit == "sentence":
            parts = [x for x in re.split(r"(?<=[。！？.!?])\s+", btext.strip()) if x.strip()]
        else:
            parts = [x for x in re.split(r"\n\s*\n", btext.strip()) if x.strip()]
        for j, part in enumerate(parts):
            head = part.splitlines()[0].strip()
            declared = bool(HEAD.match(head) or NUMHEAD.match(head))
            ir.units.append(Unit(index=idx, block=bi, label=head[:40], text=part.strip()))
            if declared:
                ir.marks.append(Mark(unit=idx, kind="declared", detail=head[:40]))
            tail = part[-40:]
            lead = part[:40]
            if any(k in tail for k in CLOSE):
                ir.marks.append(Mark(unit=idx, kind="prepare", detail="段末收束词"))
            if any(k in lead for k in OPEN):
                ir.marks.append(Mark(unit=idx, kind="respond", detail="段首连接词"))
            idx += 1
    if not ir.tracks:
        ir.tracks.append(Track(name="TOPIC", kind="set"))
    for u in ir.units:
        w = _words(u.text)
        ir.tracks[0].samples.append(Sample(unit=u.index, value=w))
    # 高频实词另开一条轨——单一主题词轨太敏感，双轨降噪
    freq: dict[str, int] = {}
    for u in ir.units:
        for w in _words(u.text):
            freq[w] = freq.get(w, 0) + 1
    top = {w for w, c in freq.items() if c >= 2}
    if top:
        t2 = Track(name="KEYWORDS", kind="set")
        for u in ir.units:
            t2.samples.append(Sample(unit=u.index, value=_words(u.text) & top))
        ir.tracks.append(t2)
    return ir
