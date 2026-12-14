"""v0.2 测试：多块输入 + 胶囊闭环。可用 pytest 或直接函数调用运行。"""
import json
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from seam_audit.blocks import discover, load, parse_blocks, infer_adapter
from seam_audit.judge import Params, judge
from seam_audit import report

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
P = Params(gap_min=4, jump_max=0.55, max_restart=0.4, entry_on_adjacent=True)


def _mkblocks(root: Path, texts: dict[str, str]) -> None:
    for name, text in texts.items():
        p = root / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")


def test_discover_is_lexicographic():
    with tempfile.TemporaryDirectory() as td:
        d = Path(td)
        _mkblocks(d, {"agent_03.md": "c", "agent_01.md": "a", "agent_02.md": "b"})
        names = [p.name for p in discover(d)]
        assert names == ["agent_01.md", "agent_02.md", "agent_03.md"], names


def test_infer_adapter_by_extension():
    with tempfile.TemporaryDirectory() as td:
        d = Path(td)
        _mkblocks(d, {"a.py": "x = 1\n", "b.md": "文字\n"})
        assert infer_adapter(load(d)) == "article"
        _mkblocks(d, {"c.py": "y = 2\n"})
        assert infer_adapter(load(d)) == "code"


def test_block_index_and_cross_block():
    with tempfile.TemporaryDirectory() as td:
        d = Path(td)
        _mkblocks(d, {"a.md": "量子退相干源于环境选择。\n",
                      "b.md": "银行信贷风险依赖资本充足率。\n"})
        ir = parse_blocks(d, "article")
        assert ir.n_units() == 2
        assert [u.block for u in ir.units] == [0, 1]
        v = judge(ir, P)
        assert any(e.block_cross for e in v.entries), v.to_dict()
        assert any(e.restart for e in v.entries)


def test_provenance_has_no_absolute_path():
    with tempfile.TemporaryDirectory() as td:
        d = Path(td)
        _mkblocks(d, {"agent_01.md": "量子退相干源于环境选择。\n"})
        ir = parse_blocks(d, "article")
        blob = json.dumps(report.render_json(ir, judge(ir, P)), ensure_ascii=False)
        assert str(d).replace("\\", "/") not in blob.replace("\\", "/"), blob[:300]
        assert "{{OUT}}" not in blob
        b = ir.provenance["blocks"][0]
        assert b["name"] == "agent_01.md" and len(b["sha256"]) == 64


def test_block_report_is_deterministic():
    with tempfile.TemporaryDirectory() as td:
        d = Path(td)
        _mkblocks(d, {"a.md": "量子退相干源于环境选择。\n",
                      "b.md": "银行信贷风险依赖资本充足率。\n"})
        r1 = report.render_json(parse_blocks(d, "article"),
                                judge(parse_blocks(d, "article"), P))
        r2 = report.render_json(parse_blocks(d, "article"),
                                judge(parse_blocks(d, "article"), P))
        assert r1 == r2


def test_tampered_block_changes_report():
    with tempfile.TemporaryDirectory() as td:
        d = Path(td)
        _mkblocks(d, {"a.md": "量子退相干源于环境选择。\n",
                      "b.md": "银行信贷风险依赖资本充足率。\n"})
        before = report.render_json(parse_blocks(d, "article"),
                                    judge(parse_blocks(d, "article"), P))
        (d / "b.md").write_text("银行信贷风险依赖资本充足率。改了一个字。\n", encoding="utf-8")
        after = report.render_json(parse_blocks(d, "article"),
                                   judge(parse_blocks(d, "article"), P))
        assert before != after


def test_seamed_vs_breathing_block_dirs():
    seam = parse_blocks(EXAMPLES / "blocks_seamed", "auto")
    breath = parse_blocks(EXAMPLES / "blocks_breathing", "auto")
    vs, vb = judge(seam, P), judge(breath, P)
    assert vs.level == "fail" and vs.restart_rate > 0.8, vs.to_dict()
    assert vb.level == "pass" and vb.restart_rate == 0.0, vb.to_dict()


def _capsule_module():
    try:
        from seam_audit import capsule_bridge as cb
        cb.capsule_root()
        return cb
    except Exception:
        return None


def test_capsule_seal_verify_replay():
    cb = _capsule_module()
    if cb is None:
        print("  SKIP capsule test: ai-capsule 不可用")
        return
    with tempfile.TemporaryDirectory() as td:
        out = Path(td) / "demo.capsule"
        res = cb.seal(blocks_dir=EXAMPLES / "blocks_breathing", out=out,
                      adapter="auto", params=P)
        assert res["verify"]["ok"], res["verify"]
        assert res["level"] == "pass"
        # 配方不应含绝对路径，且必须用 {{OUT}} 占位符
        recipe = json.loads((Path(res["artifact_dir"]) / "recipe.json").read_text(encoding="utf-8"))
        assert "{{OUT}}" in " ".join(recipe["argv"])
        assert str(Path(td)).replace("\\", "/") not in " ".join(recipe["argv"]).replace("\\", "/")
        # 换目录重放，签名必须逐字节一致
        rp = cb.replay(out, Path(td) / "replay")
        assert rp.get("ok"), rp
        assert not rp.get("mismatches"), rp


def test_capsule_tamper_detected():
    cb = _capsule_module()
    if cb is None:
        print("  SKIP capsule tamper test: ai-capsule 不可用")
        return
    with tempfile.TemporaryDirectory() as td:
        out = Path(td) / "good.capsule"
        cb.seal(blocks_dir=EXAMPLES / "blocks_breathing", out=out,
                adapter="auto", params=P)
        tampered = Path(td) / "bad.capsule"
        with zipfile.ZipFile(out) as zin, zipfile.ZipFile(tampered, "w") as zout:
            for item in zin.infolist():
                data = zin.read(item.filename)
                if item.filename.endswith("seam_report.json"):
                    data = data.replace(b'"level": "pass"', b'"level": "fail"')
                zout.writestr(item, data)
        v = cb.verify(tampered)
        assert not v["ok"] and v["mismatch"], v
