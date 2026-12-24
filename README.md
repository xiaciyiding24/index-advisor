# index-advisor 指数投资量化分析顾问 v1.2.0

<a id="top"></a>

![封面：指数投资 量化顾问 — Index Investment Quantitative Advisor](assets/cover.png)

> **中文** · 指数投资量化分析：264 个指数、1,644 只 ETF 与场外联接基金，估值分位、选基评分与核心卫星配置
>
> **English** · Index-investing quant advisor: 264 indices, 1,644 ETFs and feeder funds — valuation percentiles, fund-picking scores and core-satellite allocation

**Start here / 从这里开始** · [⚡ Quickstart / 30 秒上手](#quickstart) · [English](#english) · [Download ZIP / 下载](https://github.com/xiaciyiding24/index-advisor/releases/latest/download/index-advisor.zip) · [All 29 Skills / 全部合集](https://github.com/xiaciyiding24/xiaciyiding24)

**中文** · [English](#english)

---

<!-- quickstart:start -->
## ⚡ 30 秒上手 · 30-second quickstart

**1. 让 Agent 自己装（推荐）**：把本仓库链接发给支持 `SKILL.md` 的 Agent（Claude Code / Codex / WorkBuddy 等），直接说：

> 帮我安装这个 Skill：https://github.com/xiaciyiding24/index-advisor。阅读 SKILL.md 后，用 index-advisor 比较沪深300与中证500的估值，并给我一个核心-卫星配置建议。

**Let your Agent install it (English)**: send this repo URL to a `SKILL.md`-compatible Agent and say:

> Install this skill: https://github.com/xiaciyiding24/index-advisor. Read SKILL.md and help me with my first task.

**2. 下载 ZIP / Download ZIP**

[![Download ZIP](https://img.shields.io/badge/Download_ZIP-2ea44f?style=for-the-badge&logo=github&logoColor=white)](https://github.com/xiaciyiding24/index-advisor/releases/latest/download/index-advisor.zip) [![All 29 Skills](https://img.shields.io/badge/All_29_Skills-0969da?style=for-the-badge&logo=github&logoColor=white)](https://github.com/xiaciyiding24/xiaciyiding24)

⭐ [喜欢就点个 Star / Star this repo](https://github.com/xiaciyiding24/index-advisor/stargazers) — 你的 Star 会帮助更多人发现这个 Skill。/ Your star helps more people discover it.

解压后，把仓库根目录（`SKILL.md` 所在处）放进 Agent 的 Skills 目录；也可以从命令行安装：

```bash
# 一条命令安装（推荐，自动识别 SKILL.md）/ one-command install via skills CLI
npx skills@latest add xiaciyiding24/index-advisor
# 或者 / or clone the repo
git clone https://github.com/xiaciyiding24/index-advisor.git
```

**English**: unzip the download and put the repository root (where `SKILL.md` lives) into your Agent’s skills directory, or run the git clone command above.

**环境 / Requires**：Python · see requirements.txt (includes akshare) · [完整说明 / Docs ↓](#english) · [回到顶部 / Top ↑](#top)
<!-- quickstart:end -->

---
覆盖国内全市场指数（宽基/行业/主题/策略/港股/跨境/债券/商品）、1644只场内ETF与
场外联接基金的量化分析工具。像指数基金经理一样回答三个问题：

1. **该看哪个指数？** —— 收益差距矩阵、估值分位、成份质量、预期收益横向对比
2. **该买哪只ETF？** —— 规模/费率/跟踪误差/流动性加权评分，直接给推荐
3. **现在该做什么？** —— 估值五档定投倍数、股债性价比、分批止盈纪律、方案生成

## 30秒上手

```bash
cd scripts
python index_cli.py valuation 000300                 # 沪深300估值分位+定投档位
python index_cli.py compare 000300 000905 399006 --md # 三指数横向对比
python index_cli.py etf 000300                       # 沪深300选基：买哪只
python index_cli.py tracking 510300                  # 跟踪误差拆解
python index_cli.py plan --risk balanced --capital 100000 --monthly 1000
python index_cli.py plan --account fund            # 无股票账户→场外联接基金组合（A/C自动优选）
python index_cli.py plan --account fund --formats md,pdf,pptx  # 同时出方案报告
python index_cli.py report 000300                    # md+xlsx+docx+html四件套
```

真实行情需联网（akshare）；断网演示/测试：设 `INDEX_ADVISOR_BACKEND=demo`。

## 能力全景

| 层 | 内容 |
|---|---|
| 指数目录 | 264个有ETF跟踪指数（9大类）+主流宽基，任意代码按需扩展 |
| 收益差距 | 区间收益矩阵 / 滚动收益差z-score / 相对强弱 |
| 估值 | 中证官方现值 + 乐咕21年全历史分位 + 蛋卷快照（行业主题兜底），三源交叉 |
| 质量 | 前20大权重加权ROE/增速 + CR/HHI集中度 → 质量评分 |
| 预期收益 | Bogle三因子×三情景；Monte Carlo块Bootstrap收益分布 |
| ETF | 跟踪误差双口径+偏离度三层拆解 / 折溢价 / 选基评分 / 公司格局 / 联接A\C平衡 |
| 策略 | 政策主题映射 / 估值五档定投 / 分批止盈 / 定投回测 / 方案跟踪闭环 |
| 方案 | 保守/稳健/进取核心卫星，落到具体ETF代码+金额+纪律规则 |
| 交付 | SQLite历史库、11类知识库同步、六件套报告（md/xlsx/docx/html/pdf/pptx）、42工具MCP Server |

## 目录

```
index-advisor/
├── SKILL.md            # AI使用说明（frontmatter+全量API）
├── config.yaml         # 全部阈值可调（TTL/分位窗口/评分权重/定投档位）
├── clean.py            # 交付守门（二进制/两级目录/3MB）
├── data/               # 种子目录：index_catalog.json + etf_catalog.json
├── sample/             # demo离线数据（demo_data_builder.py 重建）
├── references/         # 数据源/方法论/知识库/合规 四份深度文档
├── scripts/            # 42模块平铺（data_/quant_/etf_/strat_/reports_/knowledge_base_）
└── tests/              # 199项pytest（demo后端离线全跑）
```

## 运行时

`~/.index-advisor/`：`db/`（SQLite历史库）、`cache/`、`outputs/`（六件套报告产物）、
`kb_state.json`。二进制产物一律在包外，方便直接打包上传。

## 重要限制

- 研究工具，**非投资建议**；预期收益与MC结果依赖历史同分布假设。
- 估值分位：宽基走乐咕全历史（2005起）；行业主题走蛋卷快照（约63指数），
  覆盖不到的指数只有现值无分位（诚实降级，不硬造）。
- 成份质量首次分析需逐股拉财务（前20大约1-2分钟，之后缓存30天）。

## 测试

```bash
python -m pytest -q    # 199项
```
## English

**Index-investing quant analysis — think like an index fund manager.** A catalog of 264 ETF-tracked indices across 9 major classes plus mainstream non-ETF indices; on-demand analysis of any index code; full-market coverage of indices, ETFs and feeder funds.

<p align="right"><sub><a href="#top">↑ 中文 / Back to top</a></sub></p>

---



## 使用边界 / Usage boundaries

- **中文**：请先阅读 `SKILL.md` 与仓库内的 `references/`；核验输入、来源、假设与输出，再用于实际决策。涉及外部发送、提交、付款、投资或隐私数据时，最终操作由用户确认。
- **English**: Read `SKILL.md` and the repository references first. Verify inputs, sources, assumptions and outputs before acting. For external messages, submissions, payments, investments or private data, the user should make the final decision.

## License / 许可

MIT License © 2026 xiaciyiding24 · 可自由使用、复制、修改、合并、发布、分发、再许可及销售，须保留版权与许可声明。见 [LICENSE](LICENSE)。

<p align="right"><sub><a href="#top">↑ 中文 / Back to top</a></sub></p>
