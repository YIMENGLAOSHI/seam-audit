"""多 Agent 逐块产物入口 —— 现实里接缝最常发生的地方。

单个拼接文件是「事后还原」；真正的多 Agent 流水线给出的是一堆块文件
（``agent_01.md``、``agent_02.md`` …）。本模块把它们按确定性顺序读进来，
每块算一个生成调用（Unit.block），逐块解析后合并成统一 IR。

可复现性约束（很重要）：
  * 发现顺序按文件名字典序，不用 mtime —— 跨机器一致。
  * provenance 只记文件名 + sha256 + 字节数，**不记绝对路径** ——
    否则胶囊 replay 到 ``{{OUT}}`` 后报告里的路径变了，签名就永远对不上。
  * 每个块文件的哈希进入报告，任何一块被改都会让整份报告哈希改变。
"""
from __future__ import annotations

import hashlib
import inspect
from dataclasses import dataclass
from pathlib import Path

from .ir import IR, Unit, Sample, Track, Mark
from .adapters import get as get_adapter

DEFAULT_PATTERN = "*"


@dataclass
class Block:
    """一个生成块：现实中的一次 Agent 调用输出。"""
    name: str
    path: Path
    text: str
    sha256: str
    bytes: int


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def discover(directory: str | Path, pattern: str = DEFAULT_PATTERN) -> list[Path]:
    """确定性发现块文件：按相对路径字典序，跳过隐藏文件与目录本身。"""
    root = Path(directory)
    if not root.is_dir():
        raise ValueError(f"块目录不存在：{root}")
    paths = [p for p in root.rglob(pattern)
             if p.is_file() and not any(part.startswith(".") for part in p.relative_to(root).parts)]
    return sorted(paths, key=lambda p: p.relative_to(root).as_posix())


def load(directory: str | Path, pattern: str = DEFAULT_PATTERN) -> list[Block]:
    """读取块内容并计算哈希（哈希的是原始字节，不是解码后的文本）。"""
    root = Path(directory)
    out: list[Block] = []
    for p in discover(root, pattern):
        raw = p.read_bytes()
        out.append(Block(
            name=p.relative_to(root).as_posix(), path=p,
            text=raw.decode("utf-8", errors="replace"),
            sha256=sha256_bytes(raw), bytes=len(raw),
        ))
    return out


def infer_adapter(blocks: list[Block]) -> str:
    """按扩展名多数投票推断适配器：.py→code，.score/.music→music，其余 article。"""
    votes = {"article": 0, "code": 0, "music": 0}
    for b in blocks:
        ext = Path(b.name).suffix.lower()
        if ext == ".py":
            votes["code"] += 1
        elif ext in (".score", ".music", ".ly"):
            votes["music"] += 1
        else:
            votes["article"] += 1
    return max(votes, key=lambda k: votes[k])


def parse_blocks(directory: str | Path, adapter: str = "article", *,
                 pattern: str = DEFAULT_PATTERN, **kwargs) -> IR:
    """把块目录解析成统一 IR。

    ``adapter`` 可传 ``auto``，此时按扩展名推断。kwargs 原样传给适配器
    （如 block_sep / unit / voice）。
    """
    blocks = load(directory, pattern)
    if not blocks:
        raise ValueError(f"块目录里没有文件：{directory}")
    if adapter == "auto":
        adapter = infer_adapter(blocks)
    module = get_adapter(adapter)
    # CLI 会把所有可选参数都传下来；这里按各适配器真实签名过滤，
    # 避免把 --voice 塞给 article、把 --unit 塞给 code。
    accepted = {k for k, v in inspect.signature(module.parse).parameters.items()
                if v.kind == inspect.Parameter.KEYWORD_ONLY}
    sub_kwargs = {k: v for k, v in kwargs.items() if k in accepted}

    merged = IR(domain=f"blocks:{adapter}")
    offset = 0
    tracks: dict[str, tuple[str, float, list[Sample]]] = {}

    for bi, b in enumerate(blocks):
        sub = module.parse(b.text, **sub_kwargs)
        errs = sub.validate()
        if errs:
            raise ValueError(f"块 {b.name} 解析后 IR 非法：" + "; ".join(errs))

        mapping: dict[int, int] = {}
        for j, u in enumerate(sub.units):
            new_idx = offset + j
            mapping[u.index] = new_idx
            merged.units.append(Unit(
                index=new_idx, block=bi, label=u.label, text=u.text,
            ))
        for t in sub.tracks:
            if t.name not in tracks:
                tracks[t.name] = (t.kind, t.scale, [])
            kind, scale, samples = tracks[t.name]
            for s in t.samples:
                if s.unit in mapping:
                    samples.append(Sample(unit=mapping[s.unit], value=s.value))
        for m in sub.marks:
            if m.unit in mapping:
                merged.marks.append(Mark(
                    unit=mapping[m.unit], kind=m.kind, detail=m.detail,
                ))
        offset += len(sub.units)

    for name, (kind, scale, samples) in tracks.items():
        merged.tracks.append(Track(name=name, kind=kind, scale=scale, samples=samples))

    merged.provenance = {
        "source": "blocks",
        "adapter": adapter,
        "pattern": pattern,
        "blocks": [
            {"name": b.name, "sha256": b.sha256, "bytes": b.bytes}
            for b in blocks
        ],
    }
    errs = merged.validate()
    if errs:
        raise ValueError("合并后 IR 非法：" + "; ".join(errs))
    return merged
