# -*- coding: utf-8 -*-
"""mcp_server.py — index-advisor MCP Server（40+工具，stdio传输）。

启动：python mcp_server.py
工具分组：目录/数据(6) 量化(9) ETF(8) 策略(6) 报告/KB/跟踪(11)
全部工具返回JSON字符串（ensure_ascii=False）。
"""
from __future__ import annotations

import inspect
import json
import os
import sys
import traceback

sys.dont_write_bytecode = True
_SCRIPTS = os.path.dirname(os.path.abspath(__file__))
if _SCRIPTS not in sys.path:
    sys.path.insert(0, _SCRIPTS)

from mcp.server import Server
from mcp.server.stdio import stdio_server
try:  # mcp 1.x
    from mcp.shared.exceptions import McpError
except ImportError:  # mcp 2.x 将 McpError 更名为 MCPError
    from mcp.shared.exceptions import MCPError as McpError
import mcp.types as types

app = Server("index-advisor")

_TOOLS = {}

_JTYPE = {"str": "string", "int": "integer", "float": "number", "bool": "boolean"}


def _j(data) -> str:
    return json.dumps(data, ensure_ascii=False, default=str)


def _tool(fn, **kwargs):
    """注册工具：签名自动生成inputSchema；统一异常捕获，错误以isError返回。"""
    fn_name = kwargs.pop("name", fn.__name__)
    sig = inspect.signature(fn)
    props, required = {}, []
    for pname, p in sig.parameters.items():
        ann = p.annotation
        key = ann if isinstance(ann, str) else getattr(ann, "__name__", "string")
        props[pname] = {"type": _JTYPE.get(key, "string")}
        if p.default is p.empty:
            required.append(pname)
        else:
            props[pname]["description"] = f"默认: {p.default!r}"

    async def wrapper(**kw):
        try:
            out = fn(**kw)
            text = out if isinstance(out, str) else _j(out)
        except Exception as e:  # noqa: BLE001
            text = _j({"ok": False, "error": f"{type(e).__name__}: {e}",
                       "trace": traceback.format_exc()[-400:]})
            return types.CallToolResult(
                content=[types.TextContent(type="text", text=text)], isError=True)
        return types.CallToolResult(content=[types.TextContent(type="text", text=text)])

    wrapper.__name__ = fn_name
    wrapper.__doc__ = kwargs.pop("description", fn.__doc__ or fn_name)
    wrapper._input_schema = {"type": "object", "properties": props,
                             "required": required}
    _TOOLS[fn_name] = wrapper
    return wrapper


# ══════════════════ 目录/数据 ══════════════════

@_tool
def list_indices(category: str = "") -> str:
    """列出指数目录（category可选：宽基/行业/主题/策略/跨境/港股/商品/债券）。"""
    import data_catalog
    return _j(data_catalog.all_indices(category or None))


@_tool
def search_index(keyword: str = "") -> str:
    """按代码/名称关键词搜索指数。"""
    import data_catalog
    return _j(data_catalog.search(keyword, limit=30))


@_tool
def search_etf(keyword: str = "") -> str:
    """按代码/名称/跟踪指数搜索场内ETF。"""
    import data_etf_catalog
    return _j(data_etf_catalog.search_etf(keyword, limit=30))


@_tool
def get_index_profile(index_code: str) -> str:
    """单指数纵向画像：区间收益/分年收益/风险指标/估值档位。"""
    import quant_compare
    return _j(quant_compare.vertical_profile(index_code))


@_tool
def get_index_constituents(index_code: str, top_n: int = 20) -> str:
    """指数前N大权重成份股。"""
    import data_consensus
    return _j(data_consensus.top_weights(index_code, top_n))


@_tool
def data_quality_check(code: str) -> str:
    """数据质量体检：实时vs K线交叉验证/序列缺口/估值陈旧。"""
    import data_quality
    return _j(data_quality.check_index(code))


# ══════════════════ 量化 ══════════════════

@_tool
def compare_returns(codes: str, period: str = "1y") -> str:
    """多指数区间收益差距矩阵（period: 1m/3m/6m/1y/3y/ytd）。"""
    import quant_returns
    return _j(quant_returns.return_gap_matrix(codes.split(","), period))


@_tool
def return_gap_rolling(code_a: str, code_b: str, window: int = 252) -> str:
    """两指数滚动收益差 + z-score均值回归判断。"""
    import quant_returns
    return _j(quant_returns.rolling_spread(code_a, code_b, window))


@_tool
def get_valuation(index_code: str) -> str:
    """估值全景：PE/PB/股息率 + 多窗口历史分位 + 档位 + 定投档。"""
    import quant_valuation
    return _j(quant_valuation.valuation_report(index_code))


@_tool
def get_erp(index_code: str = "000300") -> str:
    """股债性价比：盈利收益率 − 10年国债，及历史分位。"""
    import quant_valuation
    return _j(quant_valuation.erp_report(index_code))


@_tool
def get_expected_return(index_code: str) -> str:
    """三因子预期收益（股息+增长+估值回归，乐观/中性/悲观）。"""
    import quant_expected
    return _j(quant_expected.expected_return(index_code))


@_tool
def run_montecarlo(index_code: str) -> str:
    """Monte Carlo块Bootstrap：未来1/3/5年收益分布与概率。"""
    import quant_montecarlo
    return _j(quant_montecarlo.mc_report(index_code))


@_tool
def get_constituent_quality(index_code: str, top_n: int = 20) -> str:
    """成份股质量：加权ROE/增速 + 集中度CR/HHI + 质量评分。"""
    import data_consensus
    return _j(data_consensus.quality_snapshot(index_code, top_n))


@_tool
def get_risk_metrics(index_code: str) -> str:
    """风险指标：波动/最大回撤/夏普/索提诺/卡玛/胜率/VaR。"""
    import quant_metrics
    import quant_returns
    bars = quant_returns.fetch_bars(index_code)
    return _j({"code": index_code, **quant_metrics.risk_profile(bars),
               "risk_grade": quant_metrics.risk_grade(bars)})


@_tool
def compare_indices(codes: str, include_quality: bool = False) -> str:
    """横向对比矩阵+排名（codes逗号分隔）。include_quality较慢。"""
    import quant_compare
    return _j(quant_compare.compare_indices(codes.split(","), include_quality))


# ══════════════════ ETF ══════════════════

@_tool
def select_etf(index_code: str) -> str:
    """同指数选基：规模/费率/跟踪/流动性加权评分，直接给推荐。"""
    import etf_selector
    return _j(etf_selector.select_etf(index_code))


@_tool
def get_tracking_error(etf_code: str, index_code: str = "") -> str:
    """跟踪误差年化 + 偏离度三层拆解（净值口径+价格口径）。"""
    import etf_tracking
    return _j(etf_tracking.tracking_analysis(etf_code, index_code or None))


@_tool
def get_premium(etf_code: str) -> str:
    """折溢价：现值溢价/历史溢价分布/风险提示。"""
    import etf_premium
    return _j(etf_premium.premium_report(etf_code))


@_tool
def get_liquidity(etf_code: str) -> str:
    """流动性：日均成交额/年化换手/活跃度分级。"""
    import etf_premium
    return _j(etf_premium.liquidity_report(etf_code))


@_tool
def compare_etf_companies(index_code: str) -> str:
    """同一指数各家基金公司竞争格局：规模份额/费率下限/旗舰产品。"""
    import etf_company
    return _j(etf_company.index_companies_report(index_code))


@_tool
def get_company_profile(company: str) -> str:
    """基金公司ETF版图：数量/规模/排名/类别分布。"""
    import etf_company
    return _j(etf_company.company_etf_profile(company))


@_tool
def compare_feeders(index_code: str) -> str:
    """同指数场外联接基金横比：收益/费率/A-C建议。"""
    import etf_feeder
    return _j(etf_feeder.compare_feeders(index_code))


@_tool
def get_feeder_report(feeder_code: str, index_code: str = "") -> str:
    """单只联接基金全景：业绩/费率/对ETF额外损耗/A-C盈亏平衡。"""
    import etf_feeder
    return _j(etf_feeder.feeder_report(feeder_code, index_code or None))


# ══════════════════ 策略 ══════════════════

@_tool
def analyze_policy(text: str) -> str:
    """政策文本→受益主题强度→可投资指数映射。"""
    import strat_policy
    return _j(strat_policy.analyze_policy(text))


@_tool
def list_policy_topics() -> str:
    """内置政策主题库一览。"""
    import strat_policy
    return _j(strat_policy.list_policy_topics())


@_tool
def get_dca_signals(codes: str) -> str:
    """批量定投信号：估值五档→倍数（codes逗号分隔，按倍数降序）。"""
    import strat_signal
    return _j(strat_signal.signal_batch(codes.split(",")))


@_tool
def check_take_profit(index_code: str) -> str:
    """止盈检查：分位≥90触发分批止盈计划。"""
    import strat_signal
    return _j(strat_signal.take_profit_check(index_code))


@_tool
def build_plan(risk_level: str = "balanced", capital: float = 0,
               monthly: float = 0, core: str = "000300",
               satellites: str = "", account_type: str = "stock",
               horizon_years: float = 3.0, report_formats: str = "") -> str:
    """生成投资方案：核心卫星配置+具体标的+定投/再平衡/止盈纪律。

    risk_level: conservative/balanced/aggressive；satellites逗号分隔。
    account_type: stock=有股票账户→场内ETF组合；fund=无股票账户→场外联接基金组合
    （A/C份额按 horizon_years 持有期与盈亏平衡点自动优选）。
    report_formats: 可选，逗号分隔 md,xlsx,docx,pdf,pptx，生成方案报告文件。
    """
    import strat_portfolio
    sats = [s.strip() for s in satellites.split(",") if s.strip()] or None
    plan = strat_portfolio.build_plan(
        risk_level=risk_level, capital=capital or None, monthly=monthly or None,
        core=core, satellites=sats, account_type=account_type,
        horizon_years=horizon_years or 3.0)
    fmts = [f.strip().lower() for f in (report_formats or "").split(",") if f.strip()]
    if fmts and plan.get("ok"):
        import reports_base
        payload = reports_base.build_plan_payload(plan)
        charts = {}
        if {"docx", "pdf", "pptx"} & set(fmts):
            try:
                import reports_charts
                charts = reports_charts.make_plan_charts(plan)
            except Exception:
                charts = {}
        out = {}
        if "md" in fmts:
            import reports_md
            out["md"] = reports_md.generate_plan_report(payload)["path"]
        if "xlsx" in fmts:
            import reports_excel
            out["xlsx"] = reports_excel.generate_plan_excel(payload)["path"]
        if "docx" in fmts:
            import reports_word
            out["docx"] = reports_word.generate_plan_docx(payload, charts)["path"]
        if "pdf" in fmts:
            import reports_pdf
            out["pdf"] = reports_pdf.generate_plan_pdf(payload, charts).get("path")
        if "pptx" in fmts:
            import reports_ppt
            out["pptx"] = reports_ppt.generate_plan_ppt(payload, charts).get("path")
        plan["reports"] = out
    return _j(plan)


@_tool
def backtest_dca(index_code: str, start: str = "2024-01-01",
                 monthly_amount: float = 1000) -> str:
    """定投策略回测：估值分位纪律 vs 固定金额。"""
    import quant_backtest
    return _j(quant_backtest.dca_backtest(index_code, start=start,
                                          monthly_amount=monthly_amount))


# ══════════════════ 报告/知识库/跟踪 ══════════════════

@_tool
def generate_report(index_code: str, formats: str = "md,xlsx,docx,html") -> str:
    """单指数深度报告，formats支持 md,xlsx,docx,html,pdf,pptx（逗号分隔）。

    输出到 ~/.index-advisor/outputs；PDF/PPT内嵌图表自动按原始宽高比排版。
    """
    import reports_base
    import reports_excel
    import reports_html
    import reports_md
    import reports_word
    payload = reports_base.build_index_payload(index_code)
    out = {}
    fmts = [f.strip() for f in formats.split(",")]
    if "md" in fmts:
        out["md"] = reports_md.generate_index_report(payload)["path"]
    if "xlsx" in fmts:
        out["xlsx"] = reports_excel.generate_index_excel(payload)["path"]
    need_charts = {"docx", "pdf", "pptx"} & set(fmts)
    charts = {}
    if need_charts:
        try:
            import reports_charts
            charts = reports_charts.make_index_charts(payload)
        except Exception:
            charts = {}
    if "docx" in fmts:
        out["docx"] = reports_word.generate_index_docx(payload, charts)["path"]
    if "html" in fmts:
        out["html"] = reports_html.generate_index_html(payload)["path"]
    if "pdf" in fmts:
        import reports_pdf
        out["pdf"] = reports_pdf.generate_index_pdf(payload, charts).get("path")
    if "pptx" in fmts:
        import reports_ppt
        out["pptx"] = reports_ppt.generate_index_ppt(payload, charts).get("path")
    return _j({"ok": True, "code": index_code, "reports": out})


@_tool
def add_kb_target(name: str, type: str = "", path: str = "",
                  options_json: str = "{}") -> str:
    """登记知识库同步目标（markdown/obsidian/sqlite/json/csv/ima/dify/notion/yuque/siyuan/flomo）。"""
    import knowledge_base_kb_sync as kb_sync
    return _j(kb_sync.add_target(name, type, path, json.loads(options_json or "{}")))


@_tool
def list_kb_targets() -> str:
    """列出已登记知识库目标。"""
    import knowledge_base_kb_sync as kb_sync
    return _j(kb_sync.list_targets())


@_tool
def sync_to_knowledge_base(codes: str, target: str = "") -> str:
    """指数卡+晨报信号→知识库目标（codes逗号分隔，如 000300,399006）。"""
    import quant_valuation
    import strat_signal
    import knowledge_base_kb_sync as kb_sync
    cards, signals = [], []
    for c in codes.split(","):
        c = c.strip()
        if not c:
            continue
        val = quant_valuation.valuation_report(c)
        sig = strat_signal.dca_signal(c)
        cards.append({"code": c, "name": val.get("name"), "valuation": val,
                      "signal": sig if sig.get("ok") else None})
        if sig.get("ok"):
            signals.append({"code": c, "name": sig["name"], "tier": sig["tier"],
                            "action": sig["dca"]["action"],
                            "multiple": sig["dca"]["multiple"]})
    payload = {"valuation_cards": cards, "signals": signals}
    return _j(kb_sync.sync(payload, target=target))


@_tool
def search_knowledge(keyword: str, target: str = "") -> str:
    """在本地markdown/obsidian知识库目标中全文检索。"""
    import knowledge_base_kb_reader as kb_reader
    return _j(kb_reader.search_markdown(keyword, target or None))


@_tool
def create_watch(plan_id: str, items_json: str) -> str:
    """收录方案/标的到跟踪池。items_json: [{'code','type','name','price','date'}]。"""
    import strat_watch
    return _j(strat_watch.create_watch(plan_id, json.loads(items_json)))


@_tool
def check_watch(prices_json: str) -> str:
    """跟踪回看：prices_json {'代码': 现价}，输出达标/失败/观察中与通过率。"""
    import strat_watch
    return _j(strat_watch.check_watch(json.loads(prices_json)))


@_tool
def get_watch_summary(status: str = "open") -> str:
    """跟踪池现状：按方案聚合。"""
    import strat_watch
    return _j(strat_watch.watch_summary(status))


@_tool
def get_db_stats() -> str:
    """SQLite历史库统计。"""
    import knowledge_base_store as store
    store.init_db()
    return _j(store.stats())


@_tool
def list_analysis_runs(run_type: str = "", limit: int = 20) -> str:
    """历史分析运行记录。"""
    import knowledge_base_store as store
    store.init_db()
    return _j(store.list_runs(run_type or None, limit))


@_tool
def demo_mode(on: bool = True) -> str:
    """切换demo/真实数据后端（立即生效：写环境变量，取数层每次动态读取）。"""
    os.environ["INDEX_ADVISOR_BACKEND"] = "demo" if on else "akshare"
    from utils_config import resolve_backend
    return _j({"ok": True, "backend": resolve_backend(),
               "note": "demo=离线sample数据（断网可用）；akshare=真实行情。"})


@_tool
def get_catalog_status() -> str:
    """目录时效状态：版本/年龄/伪代码行数/缺失费率行数/刷新建议。"""
    import data_catalog_refresh
    return _j(data_catalog_refresh.status())


@_tool
def batch_tracking(index_code: str, top_n: int = 5) -> str:
    """同指数前N大ETF跟踪质量横比（年化TE/偏离度/评级）。"""
    import etf_tracking
    return _j(etf_tracking.batch_tracking(index_code, top_n))


@app.list_tools()
async def list_tools() -> list[types.Tool]:
    tools = []
    for name, fn in _TOOLS.items():
        tools.append(types.Tool(name=name, description=fn.__doc__ or name,
                                inputSchema=fn._input_schema))
    return tools


@app.call_tool()
async def call_tool(name: str, arguments: dict) -> list[types.TextContent]:
    fn = _TOOLS.get(name)
    if not fn:
        try:
            raise McpError(code=-32602, message=f"未知工具 {name}")
        except TypeError:  # 旧版 mcp 需要 ErrorData 对象
            raise McpError(types.ErrorData(code=-32602, message=f"未知工具 {name}"))
    result = await fn(**(arguments or {}))
    return [result.content[0]]


async def main():
    async with stdio_server() as (read_stream, write_stream):
        await app.run(read_stream, write_stream, app.create_initialization_options())


if __name__ == "__main__":
    import anyio
    anyio.run(main)
