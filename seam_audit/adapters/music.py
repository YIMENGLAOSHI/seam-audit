"""乐谱适配器：回填到 ScoreIR 的原生领域，作为「同源对拍」的锚点。

输入是 ScoreIR 文本（`# key:` / `# voice:` / 音符行），以小节为单位，
抽取每个有音高声部的音高轨迹。认领标记复刻气口工程：
  * prepare  —— 渐弱收束 / 呼吸点（dim. /.stop / 休止前的级进）
  * respond  —— 渐强进入 / 同音级进接续
  * declared —— 段落标题、速度/调号变更、小节线重复记号
这样 seam-audit 在乐谱上的判定应与 ScoreIR quality.phrase_continuation 对齐。
"""
from __future__ import annotations

import re
from ..ir import IR, Unit, Track, Sample, Mark

# 音名必须跟八度数字，避免把 dim / Cresc 等文字里的字母误判成音
NOTE = re.compile(r"\b([A-Ga-g])([#b]?)(-?\d)\b")
BASE = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}


def _midi(token: str):
    m = NOTE.search(token)
    if not m:
        return None
    step = BASE[m.group(1).upper()]
    acc = {"#": 1, "b": -1}.get(m.group(2), 0)
    octv = int(m.group(3))
    return step + acc + (octv + 1) * 12


def parse(text: str, *, voice: str = "rh", block_sep: str | None = None) -> IR:
    blocks = re.split(re.escape(block_sep), text) if block_sep else [text]
    lines = text.splitlines()
    key = ""
    for l in lines:
        if l.startswith("# key:"):
            key = l.split(":", 1)[1].strip()
    ir = IR(domain="music", provenance={"voice": voice, "key": key, "blocks": len(blocks)})
    pitch_t = Track(name="PITCH", kind="numeric", scale=24.0)
    idx = 0
    in_voice = False
    for raw in lines:
        s = raw.strip()
        if s.startswith("# voice:"):
            in_voice = s.split(":", 1)[1].strip() == voice
            continue
        if s.startswith("#"):
            if s.startswith("# title:") or s.startswith("# tempo:") or s.startswith("# time:"):
                if idx < 40:
                    ir.marks.append(Mark(unit=max(idx - 1, 0), kind="declared", detail=s[:24]))
            continue
        if not s or not in_voice:
            continue
        # 用 finditer 取完整匹配（含八度数字）
        mids = []
        for mm in NOTE.finditer(s):
            step = BASE[mm.group(1).upper()]
            acc = {"#": 1, "b": -1}.get(mm.group(2), 0)
            mids.append(step + acc + (int(mm.group(3)) + 1) * 12)
        if not mids:
            if any(k in s.lower() for k in ("dim", "stop", "rit")):
                # 渐弱指向「即将到来的」断裂，归到下一单位（当前 idx 尚未入队）
                ir.marks.append(Mark(unit=idx, kind="prepare", detail="渐弱收束"))
            continue
        ir.units.append(Unit(index=idx, block=0, label=str(idx + 1), text=s))
        pitch_t.samples.append(Sample(unit=idx, value=float(mids[0])))
        if any(k in s.lower() for k in ("cresc", "<")):
            ir.marks.append(Mark(unit=idx, kind="respond", detail="渐强进入"))
        # 注意：小节线是每小节都有的记谱常量，不是「这里有意换题」的结构声明，
        # 不能作为认领标记，否则整首曲子的所有断裂都被豁免。
        idx += 1
    if pitch_t.samples:
        ir.tracks.append(pitch_t)
    return ir
