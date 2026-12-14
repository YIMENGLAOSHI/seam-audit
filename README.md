# seam-audit · 通用接缝审计器

> [!NOTE]
> **📌 仓库状态** · 🟢 活跃 · `Python` · 零依赖 · 独立工具产品
> 🏠 [账户主页](https://github.com/yimeng2026) ｜ 🗂 [全目录 garden-index](https://github.com/yimeng2026/garden-index)

**把「分块生成再拼接」的接缝，变成可数的判据。**

源自 [Score Universal IR](https://github.com/yimeng2026/score-universal-ir) 的气口工程：
在乐谱里，一个批评是「断断续续的」。把它拆开后发现——**断续不是缺陷，无功能的断续才是**。
渐弱收束、句读、级进续接的断是「气口」（有意的标点）；静默后的无准备大跳是「接缝」
（生成器丢线重起）。ScoreIR 把这件事变成了 `phrase_continuation` 判据。

本仓把这条判据从音乐**泛化到一切分块生成的产物**：多 Agent 协作的长文、RAG 拼接的
报告、分块生成的代码、分镜脚本、乐谱……凡是有「块边界」的地方，就可能有接缝。

## 核心模型（与领域无关）

任何产物都归约为两条并行序列（见 [`seam_audit/ir.py`](seam_audit/ir.py)）：

- **units**：生成单位（段落 / 函数 / 小节 / 镜头）
- **tracks**：在这些单位上采样的信号（主题词 / 符号名 / 音高 / 画面主体）

判定只看三件事（见 [`seam_audit/judge.py`](seam_audit/judge.py)）：

| 概念 | 含义 |
|---|---|
| **gap** | 一条信号静默了多少单位（乐谱里是休止小节；文本里段落紧邻，用 `--adjacent` 把边界当进入点） |
| **jump** | 信号再次出现时相对静默前的跳变（归一化 0–1：数值差 / Jaccard 距离 / 标签异同） |
| **claim（认领）** | 产物是否为这次断裂给了理由：收束 `prepare`、续接 `respond`、结构声明 `declared` |

**判据**：静默后的进入，若跳变 > `jump_max` 且**无任何认领**，记为一次「重启」；
重启率 > `max_restart` 即判接缝。默认参数与 ScoreIR 对齐：`gap_min=4 / jump_max=0.60 /
max_restart=0.45`。

> 一句话：**断裂不可怕，没被产物认领的断裂才可怕。**

## 快速开始

零外部依赖，Python 3.10+：

```bash
git clone https://github.com/yimeng2026/seam-audit.git && cd seam-audit

# 自检（7 个可证伪对照，无需外部文件）
python -m seam_audit.cli selftest

# 审计长文 / 代码 / 乐谱
python -m seam_audit.cli audit report.md --adapter article
python -m seam_audit.cli audit module.py --adapter code
python -m seam_audit.cli audit score.txt --adapter music

# 机器可读 / 报告落盘
python -m seam_audit.cli audit report.md --format json -o seam_report.json
python -m seam_audit.cli audit report.md --format markdown -o SEAM_REPORT.md
```

退出码：`0` = pass，`1` = warn/fail（可直接接 CI 门禁）。

## 实测：接缝与气口被正确区分

同一主题的两篇文章，一篇在段间硬切主题、一篇有收束/连接词：

```text
$ python -m seam_audit.cli audit examples/seamed_article.txt --adapter article --jump-max 0.55
[FAIL] article · 重启率 100% · 单位 5
  接缝证据： unit 2→3 静默0 跳变1.00 认领=无   # 量子段落直接跳到银行信贷

$ python -m seam_audit.cli audit examples/breathing_article.txt --adapter article --jump-max 0.55
[PASS] article · 重启率 0% · 单位 4            # 总之 / 接下来 / 与此相对 完成了认领
```

代码与乐谱同样验证：量子函数块→信贷模型脚本被抓出；乐谱里无准备大跳被点名、
加了渐弱收束（dim）后重启率从 43% 降到 0%。

## 适配器

| 适配器 | 生成单位 | 信号轨 | 认领标记 |
|---|---|---|---|
| `article` / `text` | 段落 / 句子 | 主题词集、高频词集 | 总之/综上/然而（收束）、接下来/与此相对（续接）、标题（声明） |
| `code` | def/class/顶层语句 | 标识符集、复杂度 | docstring（声明）、return（收束）、guard（续接） |
| `music` | 小节 | 音高数值 | dim/stop（收束）、cresc（续接）、调号/速度变更（声明） |

新增领域只需写一个适配器（切单位 + 抽信号 + 标认领），判定器不动 —— 这就是
「规则即数据、生成与判定分离」。

## 诚实边界

- 本工具判定的是**结构接缝**（静默后的无认领跳变），不判内容真伪，不替领域专家下结论。
- `warn` = 需人工复核；`fail` = 重启率越阈；两者都不等于「内容错了」。
- 认领标记是**启发式**（连接词/docstring/渐弱），可能被绕过，也可能误认领；这是可改进的
  规则，不是真理。规则写在适配器里，可审可改。
- 判定器只读 IR，不改写原文；渲染/生成与判定彻底分离。

## 测试

```bash
python -m seam_audit.cli selftest     # 7/7
python -m pytest tests -q             # 若装了 pytest；否则：
python -c "import sys;sys.path.insert(0,'.');import tests.test_seam_audit as m;[(getattr(m,n)()) for n in dir(m) if n.startswith('test_')]"
```

9 个单元测试覆盖：距离函数、参数对齐 ScoreIR、IR 合法性、三类适配器、确定性、
真接缝/真气口区分。

## 缘起与路线

- **v0.1**（本版）：统一 IR + 领域无关判定器 + 四个适配器 + 可证伪自检 + CLI。
- **v0.2 计划**：`--blocks DIR` 直接吃多 agent 的逐块输出；报告加原文锚点定位；
  JSON Schema 固化 IR，允许第三方写适配器。
- **v0.3 计划**：与 `ai-capsule` 联动，把「接缝审计报告」封进复现胶囊；接 CI Action。

MIT 许可。方法论：[PARADIGM-OF-NATURAL-GROWTH](https://github.com/yimeng2026/score-universal-ir/blob/main/docs/PARADIGM-OF-NATURAL-GROWTH.md)（气口工程一节）。
