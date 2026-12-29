# 协议引用（PROTOCOLS）

本仓是 `frontier-watch` 协议体系的**被审计方**，不是协议定义方。协议正文与版本历史在
[frontier-watch](https://github.com/YIMENGLAOSHI/frontier-watch)，本文件只做两件事：声明本仓适用哪些协议、声明本仓对外数字在哪里。

## 1. 适用协议

| 协议 | 名称 | 对本仓的约束力 |
|---|---|---|
| [REPRO-004](https://github.com/YIMENGLAOSHI/frontier-watch/blob/main/docs/40-repro-audit.md) | 复现双门 | **强制**。任何"复现/重现"结论须 `reproduced = numeric_match AND execution_audit_passed`；只对数字不对执行，记 `numeric_only`，不得称复现 |
| [STAT-006](https://github.com/YIMENGLAOSHI/frontier-watch/blob/main/docs/60-stat-integrity.md) | 统计完整性 | **强制**。多指标对比须报校正方法（Bonferroni/Holm/FDR）；阴性结论须给 MDE；合并结果须报 `I²`；置信度须报 ECE 与分箱 |
| [EVAL-005](https://github.com/YIMENGLAOSHI/frontier-watch/blob/main/docs/50-agent-eval.md) | Agent 评估 | **条件强制**。本仓若使用 LLM/Agent 做抽取、判定、评级，须同时报 `pass@k` 与 `pass^k` 及 95% CI |
| [FA-001](https://github.com/YIMENGLAOSHI/frontier-watch/blob/main/docs/10-formal-acceptance.md) | 形式化接受 | **条件强制**。本仓若出现形式化验证/机器证明宣称，须给三证与 `trust_anchor` |
| [DATA-003](https://github.com/YIMENGLAOSHI/frontier-watch/blob/main/docs/30-synthetic-data-admission.md) | 合成数据准入 | **条件强制**。本仓若引入合成数据，须过六件套准入，禁止未声明用途的合成样本混入评测 |
| [SIM-002](https://github.com/YIMENGLAOSHI/frontier-watch/blob/main/docs/20-residual-attribution.md) | 残差三分解 | **条件强制**。本仓若做仿真/外推，须把误差拆为模型形式、参数、状态漂移三层 |

「条件强制」= 触发即强制，未触发须在 `protocols/claims.json` 里显式写 `not_applicable` 及理由；不写视为未声明。

## 2. 对外数字的声明入口

本仓所有对外宣称的量化结论登记在 [protocols/claims.json](protocols/claims.json)。未登记的数字按描述性信息处理，不构成结论。

字段定义见 [docs/90-unified-ci.md](https://github.com/YIMENGLAOSHI/frontier-watch/blob/main/docs/90-unified-ci.md)。

## 3. CI 门禁

`.github/workflows/protocols.yml` 在每次 push / PR 时调用 `frontier-watch/tools/protocol_check.py`
校验声明文件。退出码 0 通过、1 有警告、2 存在 unsupported。

本地复现：

```bash
python .frontier-watch/tools/protocol_check.py --claims protocols/claims.json --docs .
```

## 4. 反面证据

本仓若产出了被推翻的宣称，须同时登记到 [counter-evidence](https://github.com/YIMENGLAOSHI/frontier-watch/blob/main/docs/70-counter-evidence.md) 的格式中：具体数字、可追溯来源、明确失效机制。三者缺一不入库。

## 5. 本仓专属条款

本仓 3 条 claim 全部是 demo 规模（4–5 块装配体）的实测重启率，且其中两条是同一判据的两端。规模与外推边界是本仓最容易被误用的地方，故单独声明。

**5.1 规模必须随数字出现。** `seam-no-claim-restart-100`（5 块，5/5）与 `seam-with-claim-restart-0`（4 块，0/4）都是 demo 规模结果。引用时必须连同块数与分母写出，不得表述为「多块装配体重启率 100%」这类去除规模的结论，也不得据此外推到工程规模或量产一致性。

**5.2 100% 与 0% 是判据有效性验证，不是可靠性水平。** 这两条的差别来自「有没有接缝认领」，用于证明该判据能区分故障与正常装配。把 100% 当作器件固有失效率、或把 0% 当作优化后的可靠性指标，都是误读。

**5.3 0% 不得脱离对照组单独引用。** `seam-with-claim-restart-0` 的 0% 只有与 `seam-no-claim-restart-100` 成对出现才有信息量。单独报 0% 会被读成「该装配方式在任何条件下都不会重启失败」。

**5.4 改造前后对比须写改造内容与样本量。** `seam-dim-43-to-0`（43% → 0%）必须连同「加渐弱收束（dim）」这一具体改造与前后各自样本量写出。不得只报改造后的 0%，也不得把 43% 当作基线可靠性水平。

**5.5 重启率不是寿命或故障率。** 重启率描述的是装配后能否稳定启动，与长期寿命、失效率、MTBF 不是同一指标，本仓禁止互相替代。
