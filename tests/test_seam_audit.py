"""pytest 测试：可证伪门禁。运行：python -m pytest tests -q"""
import sys
sys.path.insert(0, ".")

from seam_audit.ir import IR, Unit, Track, Sample, Mark, distance
from seam_audit.judge import Params, judge
from seam_audit.adapters import text, code, music, article
from seam_audit.selftest import run_selftest


def mk(samples, marks=None, kind="set", blocks=None):
    n = max(u for u, _ in samples) + 1
    ir = IR(domain="t")
    blocks = blocks or {}
    for i in range(n):
        ir.units.append(Unit(index=i, block=blocks.get(i, 0)))
    t = Track(name="S", kind=kind)
    for u, v in samples:
        t.samples.append(Sample(unit=u, value=v))
    ir.tracks.append(t)
    for m in marks or []:
        ir.marks.append(Mark(unit=m[0], kind=m[1]))
    return ir


def test_distance_functions():
    assert distance("label", "a", "a") == 0.0
    assert distance("label", "a", "b") == 1.0
    assert distance("set", {"a", "b"}, {"a", "b"}) == 0.0
    assert distance("set", {"a"}, {"b"}) == 1.0
    assert abs(distance("numeric", 0, 12, 24.0) - 0.5) < 1e-9


def test_selftest_all_pass():
    results = run_selftest()
    assert all(ok for _, ok, _ in results), results


def test_params_alignment_with_scoreir_defaults():
    p = Params()
    assert p.gap_min == 4 and abs(p.jump_max - 0.60) < 1e-9
    assert abs(p.max_restart - 0.45) < 1e-9


def test_ir_validation():
    ir = mk([(0, {"a"}), (2, {"b"})])
    assert ir.validate() == []
    ir.tracks[0].samples[1].unit = 99
    assert any("不存在" in e for e in ir.validate())


def test_text_adapter_detects_seam():
    seamed = """量子退相干源于环境诱导的超位置选择。约化密度矩阵的非对角元迅速衰减。

银行信贷风险模型依赖资本充足率要求。巴塞尔协议规定风险加权资产的计提比例。

表面码阈值约为百分之一。逻辑错误率随码距指数下降。"""
    ir = article.parse(seamed)
    v = judge(ir, Params(jump_max=0.5, max_restart=0.4, entry_on_adjacent=True))
    assert v.level in ("warn", "fail"), v.to_dict()


def test_text_adapter_breath_pass():
    breathing = """量子退相干源于环境诱导的超位置选择。总之，环境持续读取系统。

接下来看工程后果。超导量子比特的相干时间受材料缺陷限制。

与此相对，量子纠错走了另一条路。表面码阈值约为百分之一。"""
    ir = article.parse(breathing)
    v = judge(ir, Params(jump_max=0.5, max_restart=0.4, entry_on_adjacent=True))
    assert v.level == "pass", v.to_dict()


def test_code_adapter_units_and_seam():
    src = '''def build_gate(theta):
    c = np.cos(theta)
    return c

y = data["default"]
model = GradientBoosting()
model.fit(X, y)
print(model)
'''
    ir = code.parse(src)
    assert ir.n_units() >= 4
    v = judge(ir, Params(jump_max=0.45, max_restart=0.3, entry_on_adjacent=True))
    assert any(e.restart for e in v.entries), v.to_dict()


def test_music_adapter_parses_bars():
    src = """# voice: rh
1: C5 E5 G5
2: B4 G4 E4
dim
3: C5 E5 G5
4: B4 G4 E4
"""
    ir = music.parse(src)
    assert ir.n_units() == 4
    assert len(ir.tracks) == 1 and ir.tracks[0].kind == "numeric"
    assert any(m.kind == "prepare" for m in ir.marks)


def test_determinism():
    src = "量子退相干源于环境选择。总之机制明确。接下来看工程。模型相干时间受限。"
    ir1 = text.parse(src, unit="sentence")
    ir2 = text.parse(src, unit="sentence")
    v1 = judge(ir1, Params(entry_on_adjacent=True))
    v2 = judge(ir2, Params(entry_on_adjacent=True))
    assert v1.to_dict() == v2.to_dict()
