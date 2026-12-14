# -*- coding: utf-8 -*-
"""M4 政策分析测试。"""
import strat_policy as sp


def test_list_topics():
    topics = sp.list_policy_topics()
    assert len(topics) >= 15
    assert all(t["topic"] and t["keywords"] for t in topics)


def test_analyze_policy_ai_text():
    text = "国务院召开会议，部署人工智能+行动，加快建设算力基础设施，推动大模型产业落地。"
    r = sp.analyze_policy(text)
    assert r["ok"] is True
    topic_names = [m["topic"] for m in r["matched_topics"]]
    assert "人工智能+" in topic_names
    top = r["matched_topics"][0]
    assert "人工智能" in top["matched_keywords"]
    assert top["strength"] >= 55
    assert r["investable_indices"], "AI主题应映射出指数"
    assert any("AI" in i["name"] or "人工智能" in i["name"] or "云计算" in i["name"]
               or "机器人" in i["name"] for i in r["investable_indices"])
    assert "研究性推演" in r["disclaimer"]


def test_analyze_policy_multi_topic():
    text = "继续推进新能源转型和双碳目标，同时实施设备更新与以旧换新政策。"
    r = sp.analyze_policy(text)
    assert r["matched_count"] >= 2
    strengths = [m["strength"] for m in r["matched_topics"]]
    assert strengths == sorted(strengths, reverse=True)


def test_analyze_policy_strength_cap():
    text = "人工智能大模型算力AI+智能经济"
    r = sp.analyze_policy(text)
    assert r["matched_topics"][0]["strength"] == 100  # 封顶


def test_analyze_policy_empty():
    assert sp.analyze_policy("")["ok"] is False
    assert sp.analyze_policy("   ")["ok"] is False


def test_analyze_policy_no_hit():
    r = sp.analyze_policy("今天天气不错")
    assert r["ok"] is False and r["matched_count"] == 0


def test_investable_indices_have_etf_flag():
    text = "大力发展创新药和生物医药产业。"
    r = sp.analyze_policy(text)
    inv = r["investable_indices"]
    assert inv
    assert all({"code", "name", "category", "has_etf"} <= set(i) for i in inv)


def test_policy_strength_reverse_lookup():
    text = "定调活跃资本市场，建设金融强国，鼓励中长期资金入市。"
    r = sp.analyze_policy(text)
    # 取映射出的第一个指数做反查
    code = r["investable_indices"][0]["code"]
    s = sp.policy_strength_for_index(code, [text])
    assert s["policy_strength_total"] > 0
    assert s["hits"][0]["topic"]
    s0 = sp.policy_strength_for_index("000001", [text])
    assert s0["policy_strength_total"] >= 0
