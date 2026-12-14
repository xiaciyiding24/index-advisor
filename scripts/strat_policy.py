# -*- coding: utf-8 -*-
"""政策分析：政策文本 → 受益主题 → 可投资指数映射。

内置政策主题库（可维护），通过关键词命中做强度评分，再落到目录中的
行业/主题指数。政策→行情的传导有时滞且存在证伪风险，输出始终附声明。
"""

POLICY_LIB = [
    {"topic": "新质生产力/科技自立", "keywords": ["新质生产力", "科技自立", "卡脖子", "国产替代", "硬科技"],
     "index_keywords": ["半导体", "芯片", "科技", "软件", "5G", "计算机"]},
    {"topic": "人工智能+", "keywords": ["人工智能", "AI+", "大模型", "算力", "智能经济"],
     "index_keywords": ["人工智能", "AI", "云计算", "大数据", "机器人"]},
    {"topic": "设备更新与以旧换新", "keywords": ["设备更新", "以旧换新", "消费品换新", "技改"],
     "index_keywords": ["家电", "汽车", "机械", "机床"]},
    {"topic": "低空经济", "keywords": ["低空经济", "通用航空", "无人机", "eVTOL"],
     "index_keywords": ["航空", "军工", "国防"]},
    {"topic": "数字经济/数据要素", "keywords": ["数字经济", "数据要素", "东数西算", "数字化转型"],
     "index_keywords": ["数据", "数字经济", "云计算", "软件"]},
    {"topic": "新能源转型", "keywords": ["新能源", "双碳", "碳中和", "光伏", "储能", "新能源车"],
     "index_keywords": ["光伏", "新能源", "碳中和", "电池", "绿色"]},
    {"topic": "创新药/医疗健康", "keywords": ["创新药", "生物医药", "医疗", "集采优化", "医疗设备"],
     "index_keywords": ["医药", "医疗", "创新药", "生物"]},
    {"topic": "国防军工", "keywords": ["国防", "军队现代化", "军工", "练兵备战"],
     "index_keywords": ["军工", "国防", "航空"]},
    {"topic": "金融强国/资本市场", "keywords": ["金融强国", "资本市场", "活跃资本市场", "中长期资金"],
     "index_keywords": ["证券", "券商", "银行", "保险", "金融"]},
    {"topic": "地产链稳增长", "keywords": ["房地产", "保交楼", "城市更新", "收储", "好房子"],
     "index_keywords": ["地产", "房地产", "建材", "家电", "基建"]},
    {"topic": "国企改革/市值管理", "keywords": ["国企改革", "市值管理", "央企", "中特估", "分红"],
     "index_keywords": ["央企", "国企", "红利"]},
    {"topic": "扩大内需/消费", "keywords": ["扩内需", "促消费", "消费券", "内需", "服务消费"],
     "index_keywords": ["消费", "食品饮料", "白酒", "家电", "旅游"]},
    {"topic": "粮食安全/乡村振兴", "keywords": ["粮食安全", "种业振兴", "乡村振兴", "农业"],
     "index_keywords": ["农业", "农牧", "种业"]},
    {"topic": "一带一路/基建出海", "keywords": ["一带一路", "基建出海", "国际工程", "沿线国家"],
     "index_keywords": ["基建", "一带一路", "工程"]},
    {"topic": "银发经济/养老", "keywords": ["银发经济", "养老", "老龄化", "康养"],
     "index_keywords": ["养老", "医疗", "医药"]},
]

DISCLAIMER = ("政策映射为研究性推演：政策传导存在时滞、力度不确定，受益指数可能"
              "已提前定价（利好兑现），不构成投资建议。")


def list_policy_topics() -> list:
    return [{"topic": t["topic"], "keywords": t["keywords"]} for t in POLICY_LIB]


def _resolve_indices(index_keywords: list) -> list:
    """关键词 → 目录指数（含已跟踪ETF的优先）。"""
    import data_catalog
    import data_etf_catalog
    seen, out = set(), []
    for kw in index_keywords:
        for idx in data_catalog.search(kw, limit=8):
            if idx["code"] in seen:
                continue
            seen.add(idx["code"])
            out.append({"code": idx["code"], "name": idx["name"],
                        "category": idx["category"],
                        "has_etf": data_etf_catalog.has_etf(idx["code"])})
    return out[:10]


def analyze_policy(text: str) -> dict:
    """政策文本 → 命中主题（强度评分）→ 受益指数。"""
    if not text or not text.strip():
        return {"ok": False, "reason": "政策文本为空"}
    matched = []
    for t in POLICY_LIB:
        kw_hits = [k for k in t["keywords"] if k in text]
        if not kw_hits:
            continue
        strength = min(100, 40 + 15 * len(kw_hits))
        matched.append({"topic": t["topic"],
                        "matched_keywords": kw_hits,
                        "strength": strength,
                        "indices": _resolve_indices(t["index_keywords"])})
    matched.sort(key=lambda m: -m["strength"])
    # 命中的可投资指数汇总（去重，保留最高强度主题归属）
    investable = []
    seen = set()
    for m in matched:
        for i in m["indices"]:
            if i["code"] in seen:
                continue
            seen.add(i["code"])
            investable.append({**i, "via_topic": m["topic"], "strength": m["strength"]})
    return {"ok": bool(matched), "matched_topics": matched,
            "matched_count": len(matched),
            "investable_indices": investable[:15],
            "note": "强度评分=40基础分+每命中关键词15分（封顶100），仅表征文本相关度" if matched else "",
            "disclaimer": DISCLAIMER}


def policy_strength_for_index(code: str, texts: list) -> dict:
    """反向查询：给定指数在若干政策文本中的总政策强度。"""
    import data_catalog
    code = data_catalog.normalize_code(code)
    total = 0
    hits = []
    for i, text in enumerate(texts):
        r = analyze_policy(text)
        for inv in r.get("investable_indices", []):
            if inv["code"] == code:
                total += inv["strength"]
                hits.append({"text_index": i, "topic": inv["via_topic"],
                             "strength": inv["strength"]})
    return {"code": code, "policy_strength_total": total,
            "hits": hits,
            "note": "多次政策提及累积强度，可用于横向比较政策关注度" if hits else "无直接政策命中"}
