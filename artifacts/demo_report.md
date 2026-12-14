# seam-audit 端到端演示报告

## 自检：7 个可证伪对照

- 命令：`-m seam_audit.cli selftest`
- 期望退出码 0 · 实际 0 · **✓ 通过**

```text
[PASS] 连续产物不误报: level=pass entries=0
[PASS] 真接缝被抓出: level=fail rate=100%
[PASS] 真气口不误报: level=pass rate=0% claims=[['prepare', 'respond'], ['prepare', 'respond']]
[PASS] 结构声明豁免: claims=[['declared']]
[PASS] 跨块延续不误报: entries=[(True, 0.0, [])]
[PASS] 跨块突变必须抓: entries=[(True, 1.0, [], True)]
[PASS] 低跳变不判重启: jump=[0.3333]

7/7 通过
```

## 长文·接缝版（应判 fail）

- 命令：`-m seam_audit.cli audit examples/seamed_article.txt --adapter article --jump-max 0.55`
- 期望退出码 1 · 实际 1 · **✓ 通过**

```text
[FAIL] article · 重启率 100% · 单位 5 · 块 1
  TOPIC        进入   4 · 重启   4 · 100% <== 接缝
  接缝证据：
    TOPIC unit 0→1 静默0 跳变1.00 跨块=N 认领=无
    TOPIC unit 1→2 静默0 跳变1.00 跨块=N 认领=无
    TOPIC unit 2→3 静默0 跳变1.00 跨块=N 认领=无
    TOPIC unit 3→4 静默0 跳变1.00 跨块=N 认领=无
```

## 长文·气口版（应判 pass）

- 命令：`-m seam_audit.cli audit examples/breathing_article.txt --adapter article --jump-max 0.55`
- 期望退出码 0 · 实际 0 · **✓ 通过**

```text
[PASS] article · 重启率 0% · 单位 4 · 块 1
  TOPIC        进入   3 · 重启   0 · 0%
```

## 乐谱·无准备大跳（应判 fail）

- 命令：`-m seam_audit.cli audit examples/score_seam.txt --adapter music --gap-min 0 --jump-max 0.3 --max-restart 0.3`
- 期望退出码 1 · 实际 1 · **✓ 通过**

```text
[FAIL] music · 重启率 43% · 单位 8 · 块 1
  PITCH        进入   7 · 重启   3 · 43% <== 接缝
  接缝证据：
    PITCH unit 3→4 静默0 跳变1.00 跨块=N 认领=无
    PITCH unit 5→6 静默0 跳变0.62 跨块=N 认领=无
    PITCH unit 6→7 静默0 跳变0.58 跨块=N 认领=无
```

## 乐谱·渐弱收束气口（应判 pass）

- 命令：`-m seam_audit.cli audit examples/score_breath.txt --adapter music --gap-min 0 --jump-max 0.3 --max-restart 0.3`
- 期望退出码 0 · 实际 0 · **✓ 通过**

```text
[PASS] music · 重启率 0% · 单位 8 · 块 1
  PITCH        进入   7 · 重启   0 · 0%
```

---

**5/5 项通过**
