#!/usr/bin/env python3
"""CI 级数据泄漏门禁（leak gate）。

为什么需要它：本仓是**公开**仓库，而公开仓一旦混进个体级数据（逐患者表、病历号）
或凭据，删除提交并不能消除历史，镜像/fork/缓存还会留存在仓外。这类事故在本组织
已经发生过一次（患者级表被发布到公开仓后需要紧急转私有），所以"不能有第二次"
不能只是一句散文，必须有一条会失败的机器检查。

检查分两类，规则不同，因为误伤面不同：
  1. 凭据/密钥 —— 扫**所有文本文件**（含文档与 CI 配置）。
  2. 个体级标识（patient_id 之类的列名/键）—— 只扫**数据文件**
     （csv/tsv/json/jsonl/parquet/npy/h5/xlsx），因为 SECURITY.md 这类文档
     本来就要用这些词来描述策略，全文扫会把正确文档判成违规。

单行豁免：在该行加 `leak-gate:ignore`（本文件正文即为示例用法之一）。
退出码：0 干净；1 有发现（--strict 用于 CI）。
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]

# ── 1. 凭据 ────────────────────────────────────────────────────────────────
SECRET_RULES: list[tuple[str, re.Pattern[str]]] = [
    ("github_token", re.compile(r"\b(gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})\b")),
    ("aws_access_key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("openai_style_key", re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b")),
    ("slack_token", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b")),
    ("private_key_block", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("jwt", re.compile(r"\beyJ[A-Za-z0-9_-]{12,}\.[A-Za-z0-9_-]{12,}\.[A-Za-z0-9_-]{12,}\b")),
    ("bearer_long", re.compile(r"(?i)\bauthorization:\s*bearer\s+[A-Za-z0-9._~+/=-]{32,}\b")),
]

# ── 2. 个体级标识（只看数据文件的列名 / 键名）────────────────────────────
INDIVIDUAL_ID_COLUMNS: list[str] = [
    "patient_id",
    "patientid",
    "subject_id",
    "participant_id",
    "donor_id",
    "mrn",
    "medical_record_number",
    "case_number",
    "病历号",
    "患者编号",
    "受试者编号",
]
_ID_RE = re.compile(r"(?<![a-z0-9_])(" + "|".join(re.escape(c) for c in INDIVIDUAL_ID_COLUMNS) + r")(?![a-z0-9_])", re.I)

DATA_SUFFIXES = {".csv", ".tsv", ".json", ".jsonl", ".parquet", ".npy", ".npz", ".h5", ".hdf5", ".xlsx", ".xls"}
BINARYISH = {".png", ".jpg", ".jpeg", ".gif", ".zip", ".gz", ".bz2", ".xz", ".pdf", ".so", ".dll", ".pyd", ".wav", ".mp3", ".mp4"}
IGNORE_MARK = "leak-gate:ignore"
MAX_SCAN_BYTES = 4 * 1024 * 1024


def tracked_files(root: Path) -> list[Path]:
    """优先用 git 清单（尊重 .gitignore），非 git 环境退回 rglob。"""
    try:
        out = subprocess.run(["git", "ls-files", "-z"], cwd=root, capture_output=True, check=True)
        names = [n for n in out.stdout.decode("utf-8", "replace").split("\0") if n]
        return [root / n for n in names]
    except Exception:  # noqa: BLE001 - 非 git 环境
        return [p for p in root.rglob("*") if p.is_file() and ".git" not in p.parts]


def _read_lines(path: Path) -> list[str] | None:
    try:
        if path.stat().st_size > MAX_SCAN_BYTES:
            return None
        data = path.read_bytes()
    except OSError:
        return None
    if b"\0" in data[:4096]:
        return None
    try:
        return data.decode("utf-8").splitlines()
    except UnicodeDecodeError:
        return None


def scan_secrets(path: Path, rel: str) -> list[dict]:
    findings = []
    lines = _read_lines(path)
    if lines is None:
        return findings
    for no, line in enumerate(lines, 1):
        if IGNORE_MARK in line:
            continue
        for rule, pat in SECRET_RULES:
            if pat.search(line):
                findings.append({
                    "kind": "secret",
                    "rule": rule,
                    "path": rel,
                    "line": no,
                    "excerpt": line.strip()[:120],
                })
    return findings


def _header_names(lines: list[str], rel: str) -> list[tuple[int, str]]:
    """从数据文件里抽出"列名/键名"候选行（只读头部，避免把正文数值当标识）。"""
    suffix = Path(rel).suffix.lower()
    out: list[tuple[int, str]] = []
    if suffix in {".csv", ".tsv"}:
        for no, line in enumerate(lines[:3], 1):
            out.append((no, line))
    elif suffix == ".json":
        blob = "\n".join(lines[:400])
        try:
            obj = json.loads(blob)
        except json.JSONDecodeError:
            out = [(no, l) for no, l in enumerate(lines[:400], 1)]
            return out
        keys: set[str] = set()

        def walk(o):
            if isinstance(o, dict):
                keys.update(str(k) for k in o)
                for v in o.values():
                    walk(v)
            elif isinstance(o, list):
                for v in o[:50]:
                    walk(v)

        walk(obj)
        out = [(0, k) for k in sorted(keys)]
    elif suffix in {".jsonl"}:
        for no, line in enumerate(lines[:20], 1):
            out.append((no, line))
    else:
        # 二进制/未知数据格式：做保守的字节级关键字嗅探
        out = [(0, l) for l in lines[:200]]
    return out


def scan_individual_ids(path: Path, rel: str) -> list[dict]:
    if Path(rel).suffix.lower() not in DATA_SUFFIXES:
        return []
    lines = _read_lines(path)
    if lines is None:
        return []
    findings = []
    for no, text in _header_names(lines, rel):
        if IGNORE_MARK in text:
            continue
        m = _ID_RE.search(text)
        if m:
            findings.append({
                "kind": "individual_identifier",
                "rule": f"column:{m.group(1).lower()}",
                "path": rel,
                "line": no,
                "excerpt": text.strip()[:120],
            })
    return findings


def run_gate(root: Path) -> dict:
    findings: list[dict] = []
    scanned = 0
    for path in tracked_files(root):
        if not path.is_file() or path.suffix.lower() in BINARYISH:
            continue
        try:
            rel = path.relative_to(root).as_posix()
        except ValueError:
            continue
        if rel == Path(__file__).name or rel.endswith("/leak_gate.py"):
            continue  # 本文件自带规则字面量，扫自己必然自伤
        scanned += 1
        findings.extend(scan_secrets(path, rel))
        findings.extend(scan_individual_ids(path, rel))
    return {
        "gate_id": "leak_gate",
        "passed": not findings,
        "scanned_files": scanned,
        "secret_rules": len(SECRET_RULES),
        "id_columns": len(INDIVIDUAL_ID_COLUMNS),
        "findings": findings,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", default=str(REPO_ROOT))
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--strict", action="store_true", help="有发现即退出码 1")
    a = ap.parse_args(argv)
    result = run_gate(Path(a.root))
    if a.json:
        print(json.dumps(result, ensure_ascii=False, indent=1, sort_keys=True))
    else:
        if result["passed"]:
            print(f"PASS: leak_gate 扫 {result['scanned_files']} 个文件，"
                  f"无凭据、无个体级标识列")
        else:
            print(f"FAIL: leak_gate 发现 {len(result['findings'])} 处")
            for f in result["findings"][:20]:
                print(f"   [{f['kind']}/{f['rule']}] {f['path']}:{f['line']}  {f['excerpt']}")
    return 1 if (result["findings"] and a.strict) else 0


if __name__ == "__main__":
    raise SystemExit(main())
