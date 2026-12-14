# -*- coding: utf-8 -*-
"""M1 ETF目录测试。"""
import data_etf_catalog as ec


def test_all_etfs_sane_size_and_shape():
    etfs = ec.all_etfs()
    # 目录随 refresh 增长（v1.2: 1644），只守区间与结构，不写死数量
    assert 1200 <= len(etfs) <= 5000
    assert len({e["code"] for e in etfs}) == len(etfs)  # 代码唯一
    e = etfs[0]
    assert {"code", "name", "index_code", "company", "mgmt_fee",
            "custody_fee", "scale_yi", "inception"} <= set(e)


def test_get_etf():
    e = ec.get_etf("510300")
    assert e["name"].startswith("沪深300ETF")
    assert e["index_code"] == "000300"
    assert ec.get_etf("999999") is None


def test_etfs_by_index_sorted_by_scale():
    rows = ec.etfs_by_index("000300")
    assert len(rows) == 46
    scales = [r["scale_yi"] or 0 for r in rows]
    assert scales == sorted(scales, reverse=True)
    assert rows[0]["code"] == "510300"


def test_company_name_normalized():
    """'华夏基金'与'华夏'必须归一为同一公司。"""
    cos = {e["company"] for e in ec.all_etfs()}
    assert "华夏基金" not in cos
    assert "华夏" in cos
    assert "易方达基金" not in cos
    assert "易方达" in cos


def test_companies_for_index():
    cos = ec.companies_for_index("000300")
    assert "华泰柏瑞" in cos
    assert len(cos) >= 20


def test_company_stats():
    stats = ec.company_stats()
    assert len(stats) >= 50
    top = stats[0]
    assert top["etf_count"] > 50  # 头部公司上百只ETF
    scales = [s["total_scale"] for s in stats]
    assert scales == sorted(scales, reverse=True)
    single = ec.company_stats("华泰柏瑞")
    assert len(single) == 1 and single[0]["company"] == "华泰柏瑞"


def test_fee_total():
    e = ec.get_etf("510300")
    assert ec.fee_total(e) == 0.2
    assert ec.fee_total({"mgmt_fee": None, "custody_fee": 0.05}) is None


def test_has_etf():
    assert ec.has_etf("000300")
    # 动态找一个无ETF跟踪的指数（catalog含部分主流无ETF指数）
    tracked = {e["index_code"] for e in ec.all_etfs()}
    no_etf = [i["code"] for i in __import__("data_catalog").all_indices()
              if i["code"] not in tracked]
    assert no_etf, "目录中应存在无ETF跟踪的指数"
    assert not ec.has_etf(no_etf[0])


def test_find_feeders_for_index():
    fund_list = [
        {"code": "460300", "name": "华泰柏瑞沪深300ETF联接A", "type": "联接基金", "company": "华泰柏瑞"},
        {"code": "007339", "name": "华泰柏瑞沪深300ETF联接C", "type": "联接基金", "company": "华泰柏瑞"},
        {"code": "110020", "name": "易方达沪深300ETF联接A", "type": "联接基金", "company": "易方达"},
        {"code": "110011", "name": "易方达优质精选混合", "type": "混合型", "company": "易方达"},
        {"code": "161725", "name": "招商中证白酒指数A", "type": "指数基金", "company": "招商"},
    ]
    feeders = ec.find_feeders_for_index("000300", fund_list)
    codes = {f["code"] for f in feeders}
    assert codes == {"460300", "007339", "110020"}
    assert ec.find_feeders_for_index("999999", fund_list) == []
