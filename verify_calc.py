#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Python 독립 검산 — 2027 PSST 사업계획서 작성기 (자금·손익 계산 엔진)

app.js 의 calcBudget / calcBep / ceilToManwon 과 *같은 식*을 Python으로 다시 구현해
대조용 기대값(tests/expected.json)을 만든다.

포함하는 검산:
  - 세 업종 샘플(카페 · AI/SaaS · 이커머스)의 자금 비율 · 세부 집행 합계 · BEP · 회수 개월
  - 초기창업패키지 공고 예시(정부지원 1억 · 자부담 30% → 총사업비 142,860천원, 현금 14,290천원)
  - 경계 케이스: 총 사업비 0원, 음수 입력, 세부 합계 불일치(적음/초과), 자부담 경계(딱 30% / 1원 부족),
    비율 100%·100% 초과, 변동비 == 객단가, 변동비 > 객단가(적자 구조), 객단가 0원, 고정비 0원,
    영업이익 정확히 0원, 회수 대상 0원, 회수 불가(적자), 올림(ceil) 경계, 소수점 반올림
  - 모든 출력 숫자가 유한(finite)인지, Infinity/NaN 문자열이 없는지 확인

실행:
  python3 verify_calc.py
"""
import json
import math
import os
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(BASE, "tests", "expected.json")

EPS = 1e-9
checks = 0


def check(name, cond, detail=""):
    global checks
    checks += 1
    if not cond:
        print("  FAIL  " + name + ("  → " + str(detail) if detail != "" else ""))
        raise SystemExit(1)
    return True


# ---------------------------------------------------------------------------
# app.js 와 같은 계산식
# ---------------------------------------------------------------------------
def safe_div(a, b):
    return (a / b) if b > 0 else 0.0


def round_half_up(x):
    """JS Math.round 와 같은 '0.5는 위로' 반올림 (음수는 우리 입력에서 나오지 않는다)."""
    return int(math.floor(x + 0.5))


def ceil_to_manwon(x):
    """만원 단위 올림. JS: Math.ceil(x / 10000) * 10000"""
    if not math.isfinite(x):
        return 0
    return int(math.ceil(x / 10000.0)) * 10000


def calc_budget(i):
    gov = max(0, int(i.get("gov", 0) or 0))
    cash = max(0, int(i.get("cash", 0) or 0))
    in_kind = max(0, int(i.get("inKind", 0) or 0))
    labor = max(0, int(i.get("labor", 0) or 0))
    dev = max(0, int(i.get("dev", 0) or 0))
    marketing = max(0, int(i.get("marketing", 0) or 0))
    material = max(0, int(i.get("material", 0) or 0))

    total = gov + cash + in_kind
    self_amount = cash + in_kind
    items_sum = labor + dev + marketing + material
    gap = total - items_sum

    gov_ratio = safe_div(gov, total)
    cash_ratio = safe_div(cash, total)
    in_kind_ratio = safe_div(in_kind, total)
    self_ratio = safe_div(self_amount, total)
    items_ratio = safe_div(items_sum, total)

    min_self_raw = max(0.0, float(i.get("minSelfPct", 0) or 0)) / 100.0
    min_cash_raw = max(0.0, float(i.get("minCashPct", 0) or 0)) / 100.0
    min_self = min(1.0, min_self_raw)
    min_cash = min(1.0, min_cash_raw)

    self_short = total > 0 and min_self > 0 and (self_ratio + EPS < min_self)
    cash_short = total > 0 and min_cash > 0 and (cash_ratio + EPS < min_cash)

    if gov > 0 and 0 < min_self < 1:
        min_total = ceil_to_manwon(gov / (1.0 - min_self))
    else:
        min_total = None

    min_self_amount = (min_total - gov) if min_total is not None else None
    if min_total is not None:
        min_cash_amount = ceil_to_manwon(min_total * min_cash) if min_cash > 0 else 0
    else:
        min_cash_amount = None

    self_deficit = max(0, min_self_amount - self_amount) if (self_short and min_self_amount is not None) else 0
    cash_deficit = max(0, min_cash_amount - cash) if (cash_short and min_cash_amount is not None) else 0

    return {
        "gov": gov, "cash": cash, "inKind": in_kind,
        "labor": labor, "dev": dev, "marketing": marketing, "material": material,
        "total": total, "self": self_amount, "itemsSum": items_sum, "gap": gap,
        "govRatio": gov_ratio, "cashRatio": cash_ratio, "inKindRatio": in_kind_ratio,
        "selfRatio": self_ratio, "itemsRatio": items_ratio,
        "minSelf": min_self, "minCash": min_cash,
        "minSelfRaw": min_self_raw, "minCashRaw": min_cash_raw,
        "selfShort": self_short, "cashShort": cash_short,
        "minTotal": min_total, "minSelfAmount": min_self_amount, "minCashAmount": min_cash_amount,
        "selfDeficit": self_deficit, "cashDeficit": cash_deficit,
        "mismatch": items_sum != total,
        "over": items_sum > total,
        "ratioInvalid": min_self_raw > 1 or min_cash_raw > 1,
    }


def calc_bep(i):
    fixed = max(0, int(i.get("fixed", 0) or 0))
    price = max(0, int(i.get("price", 0) or 0))
    var_cost = max(0, int(i.get("varCost", 0) or 0))
    qty = max(0, int(i.get("qty", 0) or 0))
    cash = max(0, int(i.get("cash", 0) or 0))
    extra_init = max(0, int(i.get("extraInit", 0) or 0))

    monthly_revenue = price * qty
    monthly_var = var_cost * qty
    unit_contribution = price - var_cost
    monthly_contribution = unit_contribution * qty
    monthly_profit = monthly_revenue - monthly_var - fixed
    monthly_total_cost = monthly_var + fixed
    contribution_rate = (unit_contribution / price) if price > 0 else 0.0

    bep_qty = None
    bep_revenue = None
    status = "ok"
    if price <= 0:
        status = "no_price"
    elif unit_contribution <= 0:
        status = "no_contribution"
    else:
        bep_qty = 0 if fixed == 0 else int(math.ceil(fixed / unit_contribution))
        bep_revenue = round_half_up(fixed * price / unit_contribution)

    init_invest = cash + extra_init
    payback_months = None
    payback_status = "ok"
    if init_invest <= 0:
        payback_months = 0
        payback_status = "no_invest"
    elif monthly_profit <= 0:
        payback_status = "no_profit"
    else:
        payback_months = int(math.ceil(init_invest / monthly_profit))

    return {
        "fixed": fixed, "price": price, "varCost": var_cost, "qty": qty,
        "monthlyRevenue": monthly_revenue, "monthlyVar": monthly_var, "monthlyTotalCost": monthly_total_cost,
        "unitContribution": unit_contribution, "monthlyContribution": monthly_contribution,
        "monthlyProfit": monthly_profit, "contributionRate": contribution_rate,
        "bepQty": bep_qty, "bepRevenue": bep_revenue, "status": status,
        "initInvest": init_invest, "paybackMonths": payback_months, "paybackStatus": payback_status,
        "qtyVsBep": (None if bep_qty is None else qty >= bep_qty),
    }


# ---------------------------------------------------------------------------
# 유한성 검사
# ---------------------------------------------------------------------------
def assert_finite(obj, path="root"):
    if isinstance(obj, bool):
        return
    if isinstance(obj, float):
        check("유한한 수 " + path, math.isfinite(obj), obj)
    elif isinstance(obj, int):
        pass
    elif isinstance(obj, str):
        check("NaN/Infinity 문자열 없음 " + path, obj not in ("NaN", "Infinity", "-Infinity", "undefined", "null"), obj)
    elif isinstance(obj, dict):
        for k, v in obj.items():
            assert_finite(v, path + "." + str(k))
    elif isinstance(obj, list):
        for idx, v in enumerate(obj):
            assert_finite(v, path + "[" + str(idx) + "]")


# ---------------------------------------------------------------------------
# 샘플 정의 (app.js SAMPLES 와 같은 수치)
# ---------------------------------------------------------------------------
SAMPLES = {
    "cafe": {
        "gov": 20000000, "cash": 6000000, "inKind": 4000000,
        "labor": 4000000, "dev": 3000000, "marketing": 3500000, "material": 19500000,
        "minSelfPct": 30, "minCashPct": 10,
        "fixed": 3800000, "varCost": 2100, "price": 6500, "qty": 1600, "extraInit": 0,
    },
    "saas": {
        "gov": 40000000, "cash": 0, "inKind": 0,
        "labor": 12000000, "dev": 18000000, "marketing": 6000000, "material": 4000000,
        "minSelfPct": 0, "minCashPct": 0,
        "fixed": 2400000, "varCost": 800, "price": 9900, "qty": 500, "extraInit": 1000000,
    },
    "commerce": {
        "gov": 50000000, "cash": 18000000, "inKind": 7000000,
        "labor": 9000000, "dev": 14000000, "marketing": 22000000, "material": 30000000,
        "minSelfPct": 30, "minCashPct": 10,
        "fixed": 4500000, "varCost": 4800, "price": 16900, "qty": 600, "extraInit": 0,
    },
}


def main():
    print("=" * 78)
    print("Python 독립 검산 — 2027 PSST 사업계획서 작성기")
    print("=" * 78)

    budget_cases = []
    bep_cases = []

    def add_budget(name, inp):
        res = calc_budget(inp)
        assert_finite(res, "budget:" + name)
        budget_cases.append({"name": name, "input": inp, "expect": res})
        return res

    def add_bep(name, inp):
        res = calc_bep(inp)
        assert_finite(res, "bep:" + name)
        bep_cases.append({"name": name, "input": inp, "expect": res})
        return res

    # ---------------------------------------------------------------- 샘플 3종
    print("\n[1] 업종별 샘플 3종")
    cb = add_budget("sample_cafe", {k: SAMPLES["cafe"][k] for k in
                    ("gov", "cash", "inKind", "labor", "dev", "marketing", "material", "minSelfPct", "minCashPct")})
    check("카페 총 사업비 30,000,000", cb["total"] == 30000000, cb["total"])
    check("카페 자부담 비율 33.3%", abs(cb["selfRatio"] - 1 / 3) < 1e-12, cb["selfRatio"])
    check("카페 세부 집행 합계 일치", cb["itemsSum"] == 30000000 and not cb["mismatch"], cb["gap"])
    check("카페 자부담 기준 통과", not cb["selfShort"] and not cb["cashShort"])
    kb = add_bep("sample_cafe", {k: SAMPLES["cafe"][k] for k in ("fixed", "varCost", "price", "qty", "cash", "extraInit")})
    check("카페 월 매출 10,400,000", kb["monthlyRevenue"] == 10400000, kb["monthlyRevenue"])
    check("카페 월 영업이익 3,240,000", kb["monthlyProfit"] == 3240000, kb["monthlyProfit"])
    check("카페 BEP 판매량 864건(올림)", kb["bepQty"] == 864, kb["bepQty"])
    check("카페 회수 2개월", kb["paybackMonths"] == 2 and kb["paybackStatus"] == "ok", kb["paybackMonths"])

    sb = add_budget("sample_saas", {k: SAMPLES["saas"][k] for k in
                    ("gov", "cash", "inKind", "labor", "dev", "marketing", "material", "minSelfPct", "minCashPct")})
    check("SaaS 총 사업비 40,000,000 · 자부담 0%", sb["total"] == 40000000 and sb["selfRatio"] == 0.0)
    check("SaaS 예비창업(기준 0%) 통과", not sb["selfShort"] and not sb["cashShort"])
    check("SaaS 세부 집행 일치", not sb["mismatch"])
    ks = add_bep("sample_saas", {k: SAMPLES["saas"][k] for k in ("fixed", "varCost", "price", "qty", "cash", "extraInit")})
    check("SaaS 월 매출 4,950,000", ks["monthlyRevenue"] == 4950000)
    check("SaaS 월 영업이익 2,150,000", ks["monthlyProfit"] == 2150000)
    check("SaaS BEP 판매량 264건", ks["bepQty"] == 264, ks["bepQty"])
    check("SaaS 회수 1개월(기타 초기비용 100만원)", ks["paybackMonths"] == 1 and ks["initInvest"] == 1000000, ks["paybackMonths"])
    check("SaaS BEP 매출 2,610,989 (반올림)", ks["bepRevenue"] == 2610989, ks["bepRevenue"])

    eb = add_budget("sample_commerce", {k: SAMPLES["commerce"][k] for k in
                    ("gov", "cash", "inKind", "labor", "dev", "marketing", "material", "minSelfPct", "minCashPct")})
    check("이커머스 총 사업비 75,000,000", eb["total"] == 75000000)
    check("이커머스 자부담 33.33% 기준 통과", abs(eb["selfRatio"] - 1 / 3) < 1e-12 and not eb["selfShort"] and not eb["cashShort"])
    check("이커머스 세부 집행 일치", not eb["mismatch"])
    ke = add_bep("sample_commerce", {k: SAMPLES["commerce"][k] for k in ("fixed", "varCost", "price", "qty", "cash", "extraInit")})
    check("이커머스 월 매출 10,140,000", ke["monthlyRevenue"] == 10140000)
    check("이커머스 월 영업이익 2,760,000", ke["monthlyProfit"] == 2760000)
    check("이커머스 BEP 판매량 372건", ke["bepQty"] == 372, ke["bepQty"])
    check("이커머스 회수 7개월", ke["paybackMonths"] == 7, ke["paybackMonths"])
    check("이커머스 BEP 매출 6,285,124", ke["bepRevenue"] == 6285124, ke["bepRevenue"])

    # ---------------------------------------------------------------- 공고 예시
    print("\n[2] 초기창업패키지 공고 예시 대조 (정부지원 1억 · 자부담 30%)")
    off = add_budget("official_example_early", {
        "gov": 100000000, "cash": 14290000, "inKind": 28570000,
        "labor": 0, "dev": 0, "marketing": 0, "material": 0,
        "minSelfPct": 30, "minCashPct": 10,
    })
    check("공고 예시 총사업비 142,860,000", off["total"] == 142860000, off["total"])
    check("최소 총사업비(만원 올림) 142,860,000", off["minTotal"] == 142860000, off["minTotal"])
    check("최소 자부담 42,860,000", off["minSelfAmount"] == 42860000, off["minSelfAmount"])
    check("최소 현금 14,290,000", off["minCashAmount"] == 14290000, off["minCashAmount"])
    check("공고 예시 자부담 통과(30.0%)", (not off["selfShort"]) and (not off["cashShort"]) and round(off["selfRatio"] * 100, 1) == 30.0, off["selfRatio"])

    print("\n[3] ceilToManwon 경계")
    ceil_cases = []
    for x, exp in [(0, 0), (1, 10000), (9999, 10000), (10000, 10000), (10001, 20000),
                   (142857142.85714285, 142860000), (99999999, 100000000)]:
        got = ceil_to_manwon(x)
        check("ceilToManwon(%r) = %d" % (x, exp), got == exp, got)
        ceil_cases.append({"input": x, "expect": got})

    # ---------------------------------------------------------------- 자금 경계
    print("\n[4] 자금 계산 경계 케이스")
    z = add_budget("zero_total", {"gov": 0, "cash": 0, "inKind": 0, "labor": 0, "dev": 0, "marketing": 0, "material": 0,
                                  "minSelfPct": 30, "minCashPct": 10})
    check("0원: 비율 0 · 경고 없음 · minTotal 없음", z["total"] == 0 and z["selfRatio"] == 0 and z["minTotal"] is None
          and not z["selfShort"] and not z["cashShort"] and not z["mismatch"], z)

    neg = add_budget("negative_clamped", {"gov": -5000000, "cash": -100, "inKind": 0, "labor": 0, "dev": 0, "marketing": 0,
                                         "material": 0, "minSelfPct": 30, "minCashPct": 10})
    check("음수는 0으로 보정", neg["gov"] == 0 and neg["cash"] == 0 and neg["total"] == 0, neg)
    neg2 = calc_budget({"gov": 10000000, "cash": -3000000, "inKind": 0, "labor": 0, "dev": 0, "marketing": 0,
                        "material": 0, "minSelfPct": 30, "minCashPct": 10})
    check("음수 현금 → 0으로 보고 자부담 부족 판정 (최소 총사업비 14,290,000)", neg2["cash"] == 0 and neg2["selfShort"] is True and neg2["minTotal"] == 14290000, neg2["minTotal"])

    under = add_budget("items_under", {"gov": 20000000, "cash": 6000000, "inKind": 4000000,
                                       "labor": 4000000, "dev": 3000000, "marketing": 3500000, "material": 19000000,
                                       "minSelfPct": 30, "minCashPct": 10})
    check("세부 합계 500,000 적음 → mismatch·gap 500,000", under["mismatch"] is True and under["gap"] == 500000 and under["over"] is False, under["gap"])
    over = add_budget("items_over", {"gov": 20000000, "cash": 6000000, "inKind": 4000000,
                                     "labor": 4000000, "dev": 3000000, "marketing": 3500000, "material": 20500000,
                                     "minSelfPct": 30, "minCashPct": 10})
    check("세부 합계 1,000,000 초과 → gap -1,000,000 · over", over["mismatch"] is True and over["gap"] == -1000000 and over["over"] is True, over["gap"])

    short = add_budget("self_short", {"gov": 70000000, "cash": 5000000, "inKind": 5000000,
                                      "labor": 0, "dev": 0, "marketing": 0, "material": 0, "minSelfPct": 30, "minCashPct": 10})
    check("자부담 부족: 자부담 12.5% < 30%", short["selfShort"] is True and abs(short["selfRatio"] - 0.125) < 1e-12, short["selfRatio"])
    check("최소 총사업비 100,000,000 · 최소 자부담 30,000,000", short["minTotal"] == 100000000 and short["minSelfAmount"] == 30000000)
    check("자부담 부족액 20,000,000", short["selfDeficit"] == 20000000, short["selfDeficit"])
    check("현금 부족: 비율 6.25% < 10% · 최소 현금 10,000,000 · 부족 5,000,000",
          short["cashShort"] is True and short["minCashAmount"] == 10000000 and short["cashDeficit"] == 5000000, (short["cashRatio"], short["cashDeficit"]))

    exact = add_budget("self_exact_30", {"gov": 70000000, "cash": 10000000, "inKind": 20000000,
                                         "labor": 0, "dev": 0, "marketing": 0, "material": 0, "minSelfPct": 30, "minCashPct": 10})
    check("딱 30.0% → 통과(부동소수 오차 허용)", exact["selfShort"] is False and abs(exact["selfRatio"] - 0.3) < 1e-12, exact["selfRatio"])

    just_below = add_budget("self_just_below", {"gov": 70000001, "cash": 10000000, "inKind": 20000000,
                                                "labor": 0, "dev": 0, "marketing": 0, "material": 0, "minSelfPct": 30, "minCashPct": 10})
    check("30%에서 1원 부족 → 미달 판정", just_below["selfShort"] is True, just_below["selfRatio"])
    check("1원 부족 시 최소 총사업비 100,010,000 (만원 올림)", just_below["minTotal"] == 100010000, just_below["minTotal"])

    pct100 = add_budget("min_self_100", {"gov": 10000000, "cash": 1000000, "inKind": 0,
                                         "labor": 0, "dev": 0, "marketing": 0, "material": 0, "minSelfPct": 100, "minCashPct": 0})
    check("비율 100%: minTotal 없음(0으로 나눔 방지) · 부족 판정", pct100["minTotal"] is None and pct100["selfShort"] is True and pct100["selfDeficit"] == 0, pct100["minTotal"])
    pct150 = calc_budget({"gov": 10000000, "cash": 1000000, "inKind": 0, "labor": 0, "dev": 0, "marketing": 0,
                          "material": 0, "minSelfPct": 150, "minCashPct": 0})
    check("비율 100% 초과 → ratioInvalid", pct150["ratioInvalid"] is True and pct150["minTotal"] is None, pct150["ratioInvalid"])

    swap = calc_budget({"gov": 10000000, "cash": 1000000, "inKind": 9000000, "labor": 0, "dev": 0, "marketing": 0,
                        "material": 0, "minSelfPct": 10, "minCashPct": 30})
    check("현금 기준 30% > 자부담 기준 10% → 현금 부족 판정", swap["selfShort"] is False and swap["cashShort"] is True, (swap["cashRatio"], swap["selfRatio"]))

    # ---------------------------------------------------------------- BEP 경계
    print("\n[5] 손익(BEP) 경계 케이스")
    eq = add_bep("var_equals_price", {"price": 6500, "varCost": 6500, "fixed": 3800000, "qty": 100, "cash": 5000000, "extraInit": 0})
    check("변동비 == 객단가: 공헌이익 0 · BEP 계산 불가(no_contribution)", eq["unitContribution"] == 0 and eq["bepQty"] is None
          and eq["bepRevenue"] is None and eq["status"] == "no_contribution", eq["status"])
    check("변동비 == 객단가: 월 영업이익 = -고정비", eq["monthlyProfit"] == -3800000, eq["monthlyProfit"])
    check("변동비 == 객단가: 회수 불가(no_profit) · None", eq["paybackStatus"] == "no_profit" and eq["paybackMonths"] is None)

    gt = add_bep("var_over_price", {"price": 5000, "varCost": 6000, "fixed": 1000000, "qty": 100, "cash": 0, "extraInit": 0})
    check("변동비 > 객단가: 적자 구조 · BEP 없음 · 공헌이익 -1,000", gt["unitContribution"] == -1000 and gt["bepQty"] is None
          and gt["status"] == "no_contribution")
    check("변동비 > 객단가: 월 영업이익 -1,100,000", gt["monthlyProfit"] == -1100000, gt["monthlyProfit"])
    check("초기 투자 0원 → 회수 0개월(no_invest)", gt["paybackStatus"] == "no_invest" and gt["paybackMonths"] == 0)

    zp = add_bep("price_zero", {"price": 0, "varCost": 1000, "fixed": 1000000, "qty": 50, "cash": 2000000, "extraInit": 0})
    check("객단가 0원: BEP 없음(no_price) · 매출 0 · 영업이익 -1,050,000", zp["status"] == "no_price" and zp["bepQty"] is None
          and zp["monthlyRevenue"] == 0 and zp["monthlyProfit"] == -1050000, zp["monthlyProfit"])

    zall = add_bep("all_zero", {"price": 0, "varCost": 0, "fixed": 0, "qty": 0, "cash": 0, "extraInit": 0})
    check("전부 0원: status no_price · 수익 0 · 회수 0(no_invest)", zall["status"] == "no_price" and zall["monthlyProfit"] == 0
          and zall["paybackMonths"] == 0 and zall["paybackStatus"] == "no_invest")

    fz = add_bep("fixed_zero", {"price": 10000, "varCost": 4000, "fixed": 0, "qty": 0, "cash": 0, "extraInit": 0})
    check("고정비 0원: BEP 0건 · BEP 매출 0", fz["bepQty"] == 0 and fz["bepRevenue"] == 0, (fz["bepQty"], fz["bepRevenue"]))

    pb = add_bep("profit_exact_zero", {"price": 10000, "varCost": 5000, "fixed": 2500000, "qty": 500, "cash": 3000000, "extraInit": 0})
    check("영업이익 정확히 0원", pb["monthlyProfit"] == 0 and pb["bepQty"] == 500 and pb["qtyVsBep"] is True, (pb["monthlyProfit"], pb["bepQty"]))
    check("영업이익 0원 → 회수 불가(no_profit)", pb["paybackStatus"] == "no_profit" and pb["paybackMonths"] is None)

    loss = add_bep("loss_but_bep", {"price": 10000, "varCost": 5000, "fixed": 2500000, "qty": 100, "cash": 0, "extraInit": 100000})
    check("적자지만 BEP는 계산됨: BEP 500건 · qtyVsBep False", loss["bepQty"] == 500 and loss["qtyVsBep"] is False and loss["monthlyProfit"] == -2000000, loss["bepQty"])

    c1 = add_bep("ceil_1", {"price": 100000, "varCost": 66667, "fixed": 1000000, "qty": 50, "cash": 0, "extraInit": 0})
    check("BEP 올림: 1,000,000 / 33,333 = 30.0003 → 31건", c1["bepQty"] == 31, c1["bepQty"])
    c2 = add_bep("ceil_2", {"price": 2000, "varCost": 1000, "fixed": 999999, "qty": 10, "cash": 0, "extraInit": 0})
    check("BEP 올림: 999,999 / 1,000 = 999.999 → 1,000건", c2["bepQty"] == 1000, c2["bepQty"])
    c3 = add_bep("exact_div", {"price": 2000, "varCost": 1000, "fixed": 1000000, "qty": 10, "cash": 0, "extraInit": 0})
    check("BEP 나누어떨어짐: 1,000,000 / 1,000 = 1,000건", c3["bepQty"] == 1000, c3["bepQty"])

    p1 = add_bep("payback_ceil_1", {"price": 10000, "varCost": 4000, "fixed": 1000000, "qty": 1000, "cash": 1000000, "extraInit": 0})
    check("회수 올림: 1,000,000 / 3,000,000 = 0.333 → 1개월", p1["paybackMonths"] == 1, p1["paybackMonths"])
    p2 = add_bep("payback_ceil_2", {"price": 6500, "varCost": 2100, "fixed": 3800000, "qty": 1600, "cash": 6000000, "extraInit": 0})
    check("회수 올림: 6,000,000 / 3,240,000 = 1.852 → 2개월", p2["paybackMonths"] == 2, p2["paybackMonths"])
    p3 = add_bep("payback_ceil_3", {"price": 10000, "varCost": 4000, "fixed": 3000000, "qty": 1000, "cash": 3000000, "extraInit": 1})
    check("회수 올림: 3,000,001 / 3,000,000 = 1.0000003 → 2개월", p3["paybackMonths"] == 2, p3["paybackMonths"])
    p4 = add_bep("payback_extra_init", {"price": 6500, "varCost": 2100, "fixed": 3800000, "qty": 1600, "cash": 6000000, "extraInit": 500000})
    check("회수 대상 = 자부담 현금 + 기타 초기비용 = 6,500,000 → 3개월", p4["initInvest"] == 6500000 and p4["paybackMonths"] == 3, (p4["initInvest"], p4["paybackMonths"]))

    q0 = add_bep("qty_zero", {"price": 6500, "varCost": 2100, "fixed": 3800000, "qty": 0, "cash": 0, "extraInit": 0})
    check("판매량 0건: 매출 0 · 영업이익 -3,800,000 · BEP 864건", q0["monthlyRevenue"] == 0 and q0["monthlyProfit"] == -3800000 and q0["bepQty"] == 864, q0["bepQty"])

    rnd = add_bep("rounding", {"price": 9900, "varCost": 800, "fixed": 2400000, "qty": 500, "cash": 0, "extraInit": 0})
    check("BEP 매출 반올림 2,610,989 (.0109 → 버림)", rnd["bepRevenue"] == 2610989, rnd["bepRevenue"])
    rnd2 = add_bep("rounding_half_up", {"price": 3, "varCost": 1, "fixed": 1000, "qty": 10, "cash": 0, "extraInit": 0})
    # BEP 매출 = 1000*3/2 = 1500 정수, 반올림 없음 확인
    check("BEP 매출 정수 1,500", rnd2["bepRevenue"] == 1500, rnd2["bepRevenue"])
    rnd3 = add_bep("rounding_half_boundary", {"price": 3, "varCost": 1, "fixed": 3, "qty": 1, "cash": 0, "extraInit": 0})
    # BEP 매출 = 3*3/2 = 4.5 → 0.5를 위로 올려 5 (JS Math.round 와 동일)
    check("BEP 매출 0.5 경계 반올림: 4.5 → 5 · BEP 판매량 2건", rnd3["bepRevenue"] == 5 and rnd3["bepQty"] == 2, (rnd3["bepRevenue"], rnd3["bepQty"]))

    # parseNum 반올림 규칙(0.5 위로)과 일치하는지: 소수 금액 반올림
    check("round_half_up(1234.5) = 1235", round_half_up(1234.5) == 1235)
    check("round_half_up(1234.4) = 1234", round_half_up(1234.4) == 1234)

    # ---------------------------------------------------------------- 저장
    assert_finite(budget_cases, "budget_cases")
    assert_finite(bep_cases, "bep_cases")

    out = {
        "generated_by": "verify_calc.py",
        "budget_cases": budget_cases,
        "bep_cases": bep_cases,
        "ceil_cases": ceil_cases,
        "samples": SAMPLES,
        "checks_passed": checks,
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)

    print("\n" + "=" * 78)
    print("검산 통과: %d개 확인 항목 · examples → %s" % (checks, os.path.relpath(OUT, BASE)))
    print("  budget_cases %d건 · bep_cases %d건 · ceil_cases %d건" % (len(budget_cases), len(bep_cases), len(ceil_cases)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
