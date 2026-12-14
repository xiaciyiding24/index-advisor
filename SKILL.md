---
name: index-advisor
display_name: 指数投资量化分析顾问
display_name_en: Index Investment Quantitative Advisor
description_zh: "覆盖国内全市场指数（宽基/行业/主题/策略/红利/港股/跨境/债券/商品，264个内置指数+任意代码按需扩展）、1644只ETF与场外联接基金的量化分析：收益率差距、估值分位（乐咕21年全历史+蛋卷快照双源）、成份股质量、三因子预期收益、Monte Carlo收益分布、跟踪误差与偏离度三层拆解、同指数选基评分、基金公司竞争格局、A/C份额盈亏平衡、政策主题映射、估值分位定投回测、核心卫星方案按账户分流生成（有股票账户→场内ETF组合；无股票账户→场外联接基金组合+A/C份额按持有期盈亏平衡自动优选），11类知识库同步（ima/dify/Obsidian/语雀/思源/Notion/flomo等），42 MCP工具，md/xlsx/docx/html/pdf/pptx六件套报告（中文字体注册+产物完整性校验，杜绝乱码与空图表）。"
description_en: "Full-market China index quant analysis: 264 catalogued indices + 1644 ETFs + feeder funds; return gap matrices, valuation percentiles (21y history), constituent quality, 3-factor expected returns, block-bootstrap Monte Carlo, tracking error decomposition, ETF scoring & selection, fund-company competition, A/C share break-even, policy theme mapping, valuation-driven DCA backtest, account-aware core-satellite plans (stock account -> ETF portfolio; no stock account -> feeder-fund portfolio with A/C share optimization), 11 knowledge-base syncs, 42 MCP tools, 6-format reports (md/xlsx/docx/html/pdf/pptx) with CJK font + integrity QA."
version: 1.2.0
description: >
  指数投资量化分析skill——像指数基金经理一样思考的全市场指数/ETF/联接基金分析工具。

  能力：①指数目录（264个有ETF跟踪的指数9大类+主流无ETF指数+任意代码按需分析）；
  ②收益率差距（区间收益矩阵/滚动收益差z-score均值回归判断/相对强弱）；③估值分位
  （中证官方现值+乐咕2005年起月度全历史分位+蛋卷快照行业主题兜底，三源交叉）；
  ④成份股质量（前20大权重加权ROE/净利增速+CR5/CR10/HHI集中度→质量评分）；
  ⑤未来预期收益率（Bogle三因子：股息率+盈利增长+估值均值回归，乐观/中性/悲观三情景）；
  ⑥Monte Carlo块Bootstrap（未来1/3/5年收益分布、p5-p95分位、亏损概率）；
  ⑦ETF层（年化跟踪误差净值/价格双口径、偏离度三层拆解=费率损耗+残差+折溢价扰动、
  折溢价与流动性、同指数选基加权评分直接给"买哪只"、基金公司竞争格局与版图、
  联接基金业绩费率与A/C份额盈亏平衡持有天数）；⑧政策映射（15个政策主题关键词→
  受益指数）；⑨策略纪律（估值五档定投倍数、分批止盈、估值分位定投vs定额回测、
  方案跟踪回看闭环）；⑩投资方案（保守/稳健/进取三档核心卫星，按账户分流：有股票账户→场内ETF组合，
  无股票账户→场外联接基金组合且A/C份额按计划持有期盈亏平衡点自动优选，无联接的
  指数给出明确替代说明）；⑪数据库（SQLite历史库：日线/估值/方案/跟踪闭环）；
  ⑫知识库（11类适配器：ima/dify/Obsidian/语雀/思源/Notion/flomo/markdown/sqlite/json/csv，
  幂等写入+失败隔离）；⑬报告（md+xlsx+docx+html+pdf+pptx六件套+图表；PDF注册系统中文字体、PPT设置东亚字体、全部数值经fmt守门不出现None/nan、图表空数据自动跳过、产物经魔数/zip完整性校验，输出到包外~/.index-advisor/outputs）；
  ⑭MCP Server（42工具供Agent直连）。

  数据源：akshare（主）+东方财富push2直连（兜底）+demo离线sample（测试/断网）；
  线程级硬超时+指数退避重试+磁盘缓存TTL+实时vs K线三级交叉守门。

  Triggers include: 指数分析、指数对比、指数估值、估值分位、指数定投、ETF对比、ETF选基、
  买哪只ETF、跟踪误差、跟踪偏离度、折溢价、ETF联接基金、联接基金A类C类、基金公司对比、
  成份股质量、预期收益率、Monte Carlo、指数回测、核心卫星、投资方案、政策受益板块、
  股债性价比、指数质量评分、index advisor、指数投资
tags: [指数投资, ETF, 联接基金, 量化分析, 估值分位, 预期收益率, Monte Carlo, 跟踪误差,
  偏离度, 折溢价, 选基评分, 基金公司, A类C类, 政策映射, 定投, 止盈, 回测, 核心卫星,
  投资方案, 股债性价比, 知识库, ima, dify, Obsidian, MCP, akshare, 东方财富]
---

# 指数投资量化分析顾问 index-advisor v1.1

⚠️ **重要限制（必读）**
- 全部输出为**研究参考，非投资建议**；预期收益模型依赖历史假设，不构成收益承诺。
- 真实行情需联网（akshare）；断网/测试用 `INDEX_ADVISOR_BACKEND=demo` 离线sample。
- docx/xlsx报告是二进制，输出在 `~/.index-advisor/outputs`（包外），png图表在系统temp。
- 首次调用某指数的成份质量会逐股拉基本面（有缓存），前20大约需1-2分钟属正常。

## 🆕 版本

- **v1.2.0**：①目录时效引擎 `scripts/data_catalog_refresh.py`——全市场ETF快照+官方概况
  回解真实跟踪指数代码，消灭伪代码行（152条中文字串→真实6位代码）；目录刷新至
  264指数×1644只ETF（2026-10-13）；`audit-names`/`fix-names` 保守改名（仅错名归属/
  实质背离才改，旧名进alias不失联），修正 H30199 等错名行；②量化口径修复12项：
  中证/乐咕/净值/国债序列统一升序归一、蛋卷roe/yeild小数→百分数、乐咕支持表订正为
  实际可用的12指数、`_return_over`历史不足返回None不冒充、rolling_spread改真滚动窗口、
  分位选择不用or链（0.0合法值不被跳过）、`_num` NaN/inf防御、东八区日期、快照成交额
  单位归一、clear_cache命名空间精确过滤+原子写、回测XIRR（定投资金时间价值）、
  回测PE优先乐咕全历史；③MCP 42工具：异常isError:true、未知工具-32602、
  demo_mode即时切换、catalog_status/tracking-batch新工具、知识库目标敏感键打码；
  ④CLI新增catalog/tracking-batch子命令、report取数失败友好报错+格式校验；
  conftest强制隔离运行时目录+防.pyc；clean.py默认dry-run非破坏。239项pytest测试。
- **v1.1.0**：①投资方案按账户分流——有股票账户出场内ETF组合，无股票账户出场外联接
  基金组合（A/C份额按计划持有期与盈亏平衡点自动优选、无联接指数明确兜底说明、债券/黄金
  仓位同样分流）；②报告升级为六件套：新增PDF（reportlab+中文字体注册，缺字体宁可跳过
  不出乱码）与PPT（python-pptx+东亚字体+表格行数封顶防溢出+图表按原始宽高比嵌入）；
  ③报告质量守门：reports_qa全链路数值格式化（None/NaN/inf一律渲染为"—"）、产物魔数/
  zip完整性/脏文本标记校验、图表空数据守卫。220项pytest测试。
- **v1.0.0**：全市场指数/ETF/联接基金量化分析全链路（目录→质量守门→收益差距→估值分位→
  成份质量→预期收益→MC→ETF选基→公司格局→联接A/C→政策→信号→回测→方案→跟踪闭环→
  报告→知识库→MCP）。199项pytest测试。

## 工作流

```
数据地基          量化引擎              ETF层            策略与方案         交付
data_catalog  →  quant_returns     →  etf_tracking  →  strat_policy   →  reports_四件套
data_fetcher     quant_valuation       etf_premium      strat_signal      knowledge_base_*
data_quality     quant_metrics         etf_selector     strat_portfolio   mcp_server(42)
(kb_store)       quant_expected        etf_company      quant_backtest
                 quant_montecarlo      etf_feeder       strat_watch
                 quant_compare
```

## 快速开始

```bash
cd scripts
python index_cli.py indices 行业                      # 目录
python index_cli.py profile 000300                   # 画像
python index_cli.py valuation 000300                 # 估值分位+定投档位
python index_cli.py compare 000300 000905 399006 --md  # 横向对比+报告
python index_cli.py etf 000300                       # 同指数选基→推荐买哪只
python index_cli.py tracking 510300                  # 跟踪误差/偏离度拆解
python index_cli.py plan --risk balanced --capital 100000 --monthly 1000
python index_cli.py plan --account fund --formats md,pdf,pptx  # 无股票账户→联接基金组合+报告
python index_cli.py report 510050 --formats md,xlsx,docx,html,pdf,pptx
```

Python调用（AI引导场景）：

```python
import sys; sys.path.insert(0, "scripts")
import quant_valuation, quant_expected, quant_montecarlo
print(quant_valuation.valuation_report("000300"))   # 分位/档位/定投建议
print(quant_expected.expected_return("000300"))      # 三因子三情景
print(quant_montecarlo.mc_report("000300"))          # 收益分布与概率
```

各能力入口（scripts/ 下平铺模块，函数签名即API）：

| 能力 | 模块 | 关键函数 |
|---|---|---|
| 目录/代码归一 | data_catalog | all_indices / get_index / normalize_code / secid / resolve |
| 目录时效刷新 | data_catalog_refresh | status / plan / apply / audit-names / fix-names |
| ETF目录映射 | data_etf_catalog | etfs_by_index / companies_for_index / company_stats |
| 取数（akshare+东财兜底+demo） | data_fetcher | fetch_index_daily / fetch_index_valuation / fetch_etf_spot … |
| 质量守门 | data_quality | check_index / check_etf / run_checks |
| 收益差距 | quant_returns | returns_for_periods / return_gap_matrix / rolling_spread / relative_strength |
| 估值分位+ERP | quant_valuation | valuation_report / erp_report / dca_tier |
| 风险指标 | quant_metrics | risk_profile / max_drawdown / sharpe_ratio / risk_grade |
| 预期收益 | quant_expected | expected_return / expected_return_summary |
| Monte Carlo | quant_montecarlo | mc_report / block_bootstrap_terminal_returns |
| 横纵对比 | quant_compare | compare_indices / vertical_profile |
| 跟踪误差 | etf_tracking | tracking_analysis / batch_tracking |
| 折溢价/流动性 | etf_premium | premium_report / liquidity_report |
| 选基引擎 | etf_selector | select_etf |
| 公司维度 | etf_company | index_companies_report / company_etf_profile |
| 联接基金 | etf_feeder | feeder_report / compare_feeders / ac_balance |
| 政策映射 | strat_policy | analyze_policy / list_policy_topics |
| 定投/止盈信号 | strat_signal | dca_signal / signal_batch / take_profit_check |
| 方案生成 | strat_portfolio | build_plan / auto_satellites |
| 定投回测 | quant_backtest | dca_backtest |
| 跟踪闭环 | strat_watch | create_watch / check_watch / watch_summary |
| 报告 | reports_* | build_index_payload → generate_index_report/excel/docx/html/pdf/ppt |
| 知识库 | knowledge_base_* / kb_cli | add_target / sync / search_markdown |
| 数据库 | knowledge_base_store | init_db / stats / save_run / plans / watch |

## 输出与运行时

- 运行时目录 `~/.index-advisor/`：`db/index_history.db`（SQLite，WAL）、`cache/`（TTL磁盘缓存）、
  `outputs/`（四件套报告）、`kb_state.json`（知识库幂等映射）。可用环境变量
  `INDEX_ADVISOR_HOME/DB_PATH/CACHE_DIR/OUTPUT_DIR/KB_STATE` 逐项覆盖（测试隔离用）。
- 后端：`INDEX_ADVISOR_BACKEND=akshare`（默认，真实数据）| `demo`（离线sample，91个合成文件）。

## 知识库同步（11类）

```bash
python kb_cli.py add-target 我的笔记 --type markdown --path D:/notes/index
python kb_cli.py add-target ima个人 --type ima            # 需 IMA_OPENAPI_CLIENTID/APIKEY
python kb_cli.py add-target dify库 --type dify --option dataset_id=xxx  # 需 DIFY_API_KEY
python kb_cli.py sync-index 000300,399006                 # 指数卡+晨报→全部目标
python kb_cli.py sync-plan --risk balanced                 # 方案笔记
python kb_cli.py sync-policy "政策文本..."                  # 政策笔记
python kb_cli.py search 低估                                # 本地全文检索
```

幂等三态：未变跳过/变更更新/新建；失败隔离（单目标异常不拖垮其它目标）。

## MCP Server（42工具）

`python scripts/mcp_server.py`（stdio）。分组：目录数据6（list_indices/search_index/
search_etf/get_index_profile/get_index_constituents/data_quality_check）、量化9
（compare_returns/return_gap_rolling/get_valuation/get_erp/get_expected_return/
run_montecarlo/get_constituent_quality/get_risk_metrics/compare_indices）、ETF8
（select_etf/get_tracking_error/get_premium/get_liquidity/compare_etf_companies/
get_company_profile/compare_feeders/get_feeder_report）、策略6（analyze_policy/
list_policy_topics/get_dca_signals/check_take_profit/build_plan/backtest_dca）、
报告KB跟踪11（generate_report/add_kb_target/list_kb_targets/sync_to_knowledge_base/
search_knowledge/create_watch/check_watch/get_watch_summary/get_db_stats/
list_analysis_runs/demo_mode）。

## 关键量化口径

- 跟踪误差 TE=std(ETF日收益−指数日收益)×√252 年化；偏离度=区间累计净值差；
  拆解=费率损耗(−费率%×年数)+残差(复制/现金拖累)+折溢价扰动。
- 估值分位 rank口径=(低于数+0.5×相等数)/n；窗口3/5/10年+全历史；行业主题无全历史时
  用蛋卷快照分位（已标注第三方口径）。
- 预期收益 E[R_n]=股息率+盈利增长×0.7收缩+(目标PE/当前PE)^(1/n)−1；
  目标PE分乐观(75分位)/中性(中位)/悲观(25分位)。
- Monte Carlo：全样本日收益块Bootstrap（块长20，防只采正收益日的乐观偏差），精确截断horizon。
- A/C平衡：t*=折后申购费%/销售服务费%年；短持有选C、长持有选A。
- 数据守门：实时vs日K收盘偏离≥8%判数据源异常并建议降级；估值45天未更新提示谨慎。

## 测试与交付

```bash
python -m pytest -q          # 199项测试，demo后端离线全跑（conftest自动隔离运行时目录）
python clean.py --dry-run    # 交付守门：二进制/两级目录/3MB
```

## FAQ与避坑

- **估值分位显示"蛋卷口径"**：该指数无乐咕全历史（多为行业主题），分位来自蛋卷快照
  （~63指数覆盖），全历史与快照分位可能有小幅差异，已标注来源。
- **成份质量慢**：首次逐股拉财务指标；缓存TTL 30天；`--top 10` 可减采样。
- **ETF日线无high/low（demo）**：demo样例只含close/amount/nav，跟踪分析够用；真实后端有全字段。
- **实时与K线不一致**：盘中对比存在正常波动；偏离≥8%会在报告"数据质量"节标红。
- **pytest直跑**：conftest已设 dont_write_bytecode + 运行时目录隔离，无需额外配置。

## 合规底线

只做公开数据的量化研究与纪律提示；不荐股、不承诺收益、不代客决策；所有报告与
笔记自动附带免责声明；知识库写入内容同样带"研究参考"标识。

## 更新日志

- v1.0.0（2026-09-04）：首发。241指数×1554ETF×77基金公司目录、三源估值分位、
  三因子预期收益、块Bootstrap MC、跟踪偏离三层拆解、选基评分、A/C平衡、政策映射、
  估值定投回测、核心卫星方案、跟踪闭环、11类知识库、四件套报告、40+MCP工具。

## 关联文档

- references/data-sources.md — 数据源端点与secid规则
- references/methodology.md — 全部量化口径推导
- references/knowledge-base.md — 11类知识库接入细节与凭证
- references/disclaimer.md — 合规声明全文
- README.md — 面向人的快速上手
