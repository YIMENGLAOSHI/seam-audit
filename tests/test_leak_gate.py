"""leak_gate 的已知答案测试。

这里刻意不依赖 git：临时目录不是仓库，正好走 `tracked_files()` 的
非 git 退路分支，保证该分支在 CI 上也是被验证过的。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import leak_gate  # noqa: E402


def write(tmp_path: Path, rel: str, text: str) -> None:
    p = tmp_path / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8", newline="\n")


def test_repo_itself_is_clean():
    result = leak_gate.run_gate(ROOT)
    assert result["passed"], f"本仓应无泄漏，实际：{result['findings'][:5]}"
    assert result["scanned_files"] > 10, "扫描文件数异常少，门可能是空转"


def test_patient_id_column_in_csv_is_detected(tmp_path):
    write(tmp_path, "data/harmonized.csv", "patient_id,tumor_stage\nP1,III\n")
    result = leak_gate.run_gate(tmp_path)
    kinds = {(f["kind"], f["rule"]) for f in result["findings"]}
    assert ("individual_identifier", "column:patient_id") in kinds, result["findings"]


def test_subject_id_key_in_json_is_detected(tmp_path):
    write(
        tmp_path,
        "data/records.json",
        json.dumps([{"subject_id": "S1", "value": 3}], ensure_ascii=False),
    )
    result = leak_gate.run_gate(tmp_path)
    assert any(f["rule"] == "column:subject_id" for f in result["findings"]), result["findings"]


def test_github_token_is_detected_in_source(tmp_path):
    # 假 token 只在运行时拼出来写进临时文件：本仓源码里不留 token 形状的字面量，
    # 否则这道门会把自己判成违规（它扫的是所有文本文件）。
    fake = "ghp_" + "A" * 36
    write(tmp_path, "src/client.py", f'TOKEN = "{fake}"\n')
    result = leak_gate.run_gate(tmp_path)
    assert any(f["kind"] == "secret" and f["rule"] == "github_token"
               for f in result["findings"]), result["findings"]


def test_private_key_block_is_detected(tmp_path):
    # 同理：私钥块标记也只在运行时拼出来，避免本仓源码里留有该字面量
    # ——否则这道门会先把自己判成违规（`test_repo_itself_is_clean` 就是干这个的）。
    marker = "-----BEGIN RSA " + "PRIVATE KEY-----"
    write(tmp_path, "deploy/id.pem", f"{marker}\nAAAA\n")
    result = leak_gate.run_gate(tmp_path)
    assert any(f["rule"] == "private_key_block" for f in result["findings"])


def test_ignore_marker_suppresses_finding(tmp_path):
    write(tmp_path, "data/ok.csv", "patient_id,value  # leak-gate:ignore\nP1,3\n")
    result = leak_gate.run_gate(tmp_path)
    assert not [f for f in result["findings"] if f["kind"] == "individual_identifier"], (
        "带豁免标记的行仍被报出，标记无效"
    )


def test_docs_mentioning_policy_terms_are_not_flagged(tmp_path):
    """策略文档本来就要写 patient_id 来说明禁令；扫文档会把正确文档判成违规。"""
    write(tmp_path, "SECURITY.md",
          "# 数据策略\n\n公开仓禁止出现 patient_id 逐行表。\n")
    write(tmp_path, "data/aggregate.csv", "cohort,n_cases\nBRCA,12\n")
    result = leak_gate.run_gate(tmp_path)
    assert result["passed"], f"文档/聚合数据被误伤：{result['findings']}"


def test_secrets_rules_do_not_fire_on_plain_words(tmp_path):
    write(tmp_path, "README.md", "We use tokens and keys in the tokenizer sense.\n")
    result = leak_gate.run_gate(tmp_path)
    assert result["passed"], result["findings"]
