# -*- coding: utf-8 -*-
"""M1 指数目录测试。"""
import data_catalog as dc


def test_catalog_sane_size_and_shape():
    idx = dc.all_indices()
    # 目录随 refresh 增长（v1.2: 264），只守区间与结构，不写死数量
    assert 200 <= len(idx) <= 3000
    assert len({i["code"] for i in idx}) == len(idx)  # 代码唯一
    assert all({"code", "name", "category", "exchange"} <= set(i) for i in idx)


def test_categories_nine_types():
    cats = dc.categories()
    for c in ("宽基", "行业", "主题", "策略", "跨境", "港股", "商品", "债券"):
        assert c in cats


def test_category_filter():
    broad = dc.all_indices("宽基")
    assert len(broad) >= 15
    assert all(i["category"] == "宽基" for i in broad)
    assert any(i["code"] == "000300" for i in broad)


def test_normalize_code_variants():
    assert dc.normalize_code("000300") == "000300"
    assert dc.normalize_code("sh000300") == "000300"
    assert dc.normalize_code("SH000300") == "000300"
    assert dc.normalize_code("1.000300") == "000300"
    assert dc.normalize_code("0.399006") == "399006"
    assert dc.normalize_code("000300.SH") == "000300"
    assert dc.normalize_code("sz399006") == "399006"
    assert dc.normalize_code("") == ""
    assert dc.normalize_code(None) == ""


def test_get_index():
    idx = dc.get_index("000300")
    assert idx["name"] == "沪深300"
    assert idx["category"] == "宽基"
    assert dc.get_index("sh000300")["code"] == "000300"
    assert dc.get_index("999999") is None
    assert dc.get_index("") is None


def test_search():
    hits = dc.search("白酒")
    assert any(i["code"] == "399997" for i in hits)
    hits2 = dc.search("000852")
    assert any(i["name"] == "中证1000" for i in hits2)
    assert dc.search("") == []
    assert len(dc.search("ETF", limit=5)) <= 5


def test_secid_rules():
    assert dc.secid("000300") == "1.000300"
    assert dc.secid("399006") == "0.399006"
    assert dc.secid("888888") == "1.888888"  # 未知指数按沪推断
    assert dc.etf_secid("510300") == "1.510300"
    assert dc.etf_secid("159915") == "0.159915"


def test_index_name_and_category():
    assert dc.index_name("000905") == "中证500"
    assert dc.index_name("000001") == "上证指数"
    assert dc.category_of("000300") == "宽基"
    assert dc.category_of("000001") in ("宽基", "未分类")


def test_catalog_version_present():
    assert dc.catalog_version()
