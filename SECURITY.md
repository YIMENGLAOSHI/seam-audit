# Security Policy

## 支持的版本 / Supported versions

本仓库只维护默认分支上的最新提交，历史提交不单独提供安全修复。

Only the latest commit on the default branch is supported.

## 报告漏洞 / Reporting a vulnerability

请**不要**通过公开 issue 报告安全问题。请使用 GitHub Security Advisories 私密报告：

**https://github.com/YIMENGLAOSHI/seam-audit/security/advisories/new**

（本组织账号已由 `yimeng2026` 更名为 `YIMENGLAOSHI`；旧链接会重定向，但新写的引用请用现名。）

- 我们会在 7 天内确认收到并给出初步判断；
- 修复与公告会通过 advisory 发布；若判定不修复，会记录理由。

Please report vulnerabilities privately through GitHub Security Advisories
(the link above). Do not open a public issue for security problems.

## 数据泄漏门禁 / Data-leak gate

本仓是公开仓库。**个体级数据（逐患者表、病历号、受试者编号）与凭据一旦进入公开
历史，删除提交并不能收回它**——镜像、fork、CI 缓存与第三方索引都会留在仓外。
因此这条约束由机器执行，不依赖人的记性：

```
python tools/leak_gate.py --strict     # CI 在 pytest 之前先跑这一步
```

它做两类检查，规则刻意不同，因为误伤面不同：

| 检查 | 范围 | 内容 |
|---|---|---|
| 凭据形状 | 所有文本文件 | GitHub token（`ghp_`/`github_pat_` 等）、AWS `AKIA…`、`sk-…`、Slack、PEM 私钥块、JWT、长 Bearer |
| 个体级标识 | **仅数据文件**（csv/tsv/json/jsonl/parquet/xlsx…）的列名与键名 | `patient_id`、`subject_id`、`participant_id`、`mrn`、`病历号` 等 |

个体级标识只扫数据文件而不是全文：本文档这样的策略说明**必须**出现
`patient_id` 才能讲清禁令，全文扫会把正确的文档判成违规，那种门很快会被人绕过。

确属有意引用时，在**该行**加 `leak-gate:ignore` 豁免（豁免只影响单行，不允许
整文件/整目录豁免）。测试见 `tests/test_leak_gate.py`，其中包含负向用例：
禁用扫描后检测测试必须失败，以免这道门空转。

