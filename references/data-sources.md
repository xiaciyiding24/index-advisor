# 数据源与端点

## 后端优先级

`data_fetcher.py` 统一出口：磁盘缓存(TTL) → akshare(主源) → 东方财富push2直连(兜底)
→ 腾讯ifzq K线(第三源，无nav/amount) → 全部失败抛 `DataUnavailable`。
线程级硬超时（默认30s，`data_source.timeout_seconds`）+ 指数退避重试（默认3次）。
demo后端绕过全部网络直接读 sample/。

> ⚠️ akshare的基金/指数接口多数底层也是东财服务器：东财限流时akshare会同时失败，
> 腾讯源因此不是"可选"而是必要的容灾层（实测东财限流场景真实发生）。

## PE多口径教训（重要）

中证官方（csindex）PE与乐咕PE编制方法不同（实测沪深300同日 17.39 vs 12.91，
差35%）——**分位必须同源同口径**：乐咕历史分位只对乐咕现值计算
（`valuation_report.pe_percentile_base`），官方PE单独展示为 `pe_official`；
两者差异>15%时note自动标红提示。ERP同理（`pe_source` 标注）。

## akshare 接口清单（v1.18.64 实测）

| 用途 | 接口 | 备注 |
|---|---|---|
| 指数日线 | `index_zh_a_hist(symbol, period, start_date, end_date)` | 东财源，中文章节列 |
| 指数实时 | `stock_zh_index_spot_em(symbol='沪深重要指数'/'上证系列指数')` | |
| 中证官方估值 | `stock_zh_index_value_csindex(symbol)` | **只返回近20个交易日**，PE静态/TTM+股息率，无PB |
| 乐咕PE全历史 | `stock_index_pe_lg(symbol='沪深300')` | **月度采样**2005年起约258行；仅主流宽基（上证50/沪深300/中证500/中证1000/创业板指/深证成指） |
| 乐咕PB全历史 | `stock_index_pb_lg(symbol)` | 同上口径 |
| 成分权重 | `index_stock_cons_weight_csindex(symbol)` | 按代码序返回（非权重序），权重和=100 |
| 成分股财务 | `stock_financial_analysis_indicator(symbol, start_year)` | 逐股，加权ROE/净利增速/营收增速 |
| ETF日线 | `fund_etf_hist_em(symbol, period, start, end, adjust='')` | 场内价 |
| ETF净值 | `fund_etf_fund_info_em(fund, start, end)` | 单位/累计净值+日增长率 |
| ETF全市场快照 | `fund_etf_spot_em()` | 最新价/IOPV/成交额/总市值 |
| 场外基金净值 | `fund_open_fund_info_em(symbol, indicator='单位净值走势')` | 联接基金通道 |
| 场外基金名录 | `fund_name_em()` | 全量~2万条，联接基金按名称匹配 |
| 国债收益率 | `bond_zh_us_rate(start_date)` | 中国国债收益率10年（ERP分母） |

注意：`index_value_hist_funddb` 在 1.18.64 **不存在**（已更名/移除）；`stock_a_ttm_lyr()`
无参且仅全市场口径，不能按指数查询。

## 东方财富 push2 直连（兜底）

- K线：`https://push2his.eastmoney.com/api/qt/stock/kline/get?secid={m}.{code}&klt=101&fqt=1&fields2=f51..f57`
  kline行格式 `date,open,close,high,low,volume,amount`（注意close在open后）。
- 实时批量：`https://push2.eastmoney.com/api/qt/ulist.np/get?secids=1.000300,0.399006&fields=f2,f3,f12,f13,f14`
- secid规则：`1.`=沪（5/6开头ETF与沪指数），`0.`=深（15/16开头ETF与39开头指数）；
  由 `data_catalog.secid()/etf_secid()` 统一推断。
- 基金费率页：`https://fundf10.eastmoney.com/jjfl_{code}.html`（需 Referer
  `https://fund.eastmoney.com/`；regex抓管理/托管/销售服务/申购费率）。

## 蛋卷指数估值快照（行业主题兜底）

`GET https://danjuanfunds.com/djapi/index_eva/dj` → `data.items`（~63个指数）：
`index_code`（SH/SZ/CSI前缀需剥离）、pe/pb、pe_percentile/pb_percentile（0-1）、
roe、yeild（股息率）、eva_type(low/normal/high)。按日缓存720分钟。

## 三级交叉守门（data_quality）

1. 实时价 vs 日K收盘：偏离≥3%预警、≥8%判数据源异常（建议降级K线口径）；
2. 日线序列缺口：相邻间隔>20自然日标记；
3. 估值陈旧：官方估值>45天未更新提示"估值结论需谨慎"（多为非中证编制指数）。

历史教训：同一secid东财实时与K线曾有约57%背离率，任何用于决策的数据必须交叉验证。

## 缓存TTL（config data_source.cache_ttl_minutes，环境变量 INDEX_ADVISOR_TTL_<NS> 可覆盖）

index_daily/etf_daily 720 ｜ index_valuation 1440 ｜ etf_spot/index_spot 5 ｜
cons_weight/stock_fundamental/pe_history/pb_history 43200 ｜ danjuan 720 ｜
fund_list 1440 ｜ fund_fees 10080 ｜ bond_yield 720
