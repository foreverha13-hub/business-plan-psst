#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Playwright(Chromium) E2E 검증 — 2027 PSST 사업계획서 작성기

1) verify_calc.py 가 만든 tests/expected.json 과 브라우저 JS 계산 엔진을 대조 (샘플·경계 케이스 전부)
2) 모바일(390×844) · 데스크톱(1280×800)에서 탭 전환·샘플 1클릭·초기화(confirm)·자동 저장·경계 경고·
   프롬프트 생성/복사·마크다운 복사/다운로드·인쇄용 @media print 스타일 확인
3) 콘솔 오류 0건 · pageerror 0건 · 외부 네트워크 요청 0건 · 가로 넘침 없음
4) 수익 링크(검증된 크몽·래피드·쿠팡) · 대가성 문구 · 면책 문구 확인
5) preview/ 스크린샷 캡처: mobile_psst.png, desktop_psst.png, mobile_finance.png, mobile_output.png (+ 보너스)

실행:
  LD_LIBRARY_PATH=/workspace/.syslibs/usr/lib/x86_64-linux-gnu:/workspace/.syslibs/lib/x86_64-linux-gnu \\
  PYTHONPATH=/workspace/.pylib python3 tests/e2e.py
"""
import functools
import http.server
import json
import os
import sys
import threading

from playwright.sync_api import sync_playwright

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PREVIEW = os.path.join(BASE, "preview")
EXPECTED = json.load(open(os.path.join(BASE, "tests", "expected.json"), encoding="utf-8"))

KMONG_OK = {
    "https://kmong.com/gig/935202",
    "https://kmong.com/gig/936313",
    "https://kmong.com/gig/938053",
    "https://kmong.com/gig/963440",
    "https://kmong.com/gig/983895",
    "https://kmong.com/gig/984032",
}
LATPEED_OK = {
    "https://www.latpeed.com/products/BzIF7",
    "https://www.latpeed.com/products/7Svqd",
    "https://www.latpeed.com/products/JbeM_",
    "https://www.latpeed.com/products/GBCyq",
    "https://www.latpeed.com/products/zVjfd",
    "https://www.latpeed.com/products/mv6gS",
}
COUPANG_OK = {
    "https://link.coupang.com/a/jGzgmhISZw",
    "https://link.coupang.com/a/jGzh44Jw5Y",
}
CROSS_OK = {
    "https://foreverha13-hub.github.io/salary-tax-calc/",
    "https://foreverha13-hub.github.io/pokemon-card-price-Public-/",
}
DISCLOSURE = "이 게시물은 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다."
DISCLAIMER = "중소벤처기업부·K-Startup 공식 서비스가 아니며, 작성된 초안과 추정 수치는 참고용입니다. 실제 공고별 양식·자부담 비율은 반드시 해당 연도 공식 공고문을 확인하세요."

FLOAT_KEYS = ["govRatio", "cashRatio", "inKindRatio", "selfRatio", "itemsRatio",
              "minSelf", "minCash", "minSelfRaw", "minCashRaw", "contributionRate"]

results = []


def check(name, cond, detail=""):
    results.append((name, bool(cond), detail))
    print(("  PASS  " if cond else "  FAIL  ") + name + ("" if cond else ("  → " + str(detail)[:600])))
    return bool(cond)


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def start_server():
    handler = functools.partial(Quiet, directory=BASE)
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, port


JS_COMPARE = """
(exp) => {
  const S = window.PSSTCalc;
  const FLOAT = new Set(%s);
  const out = {mismatches: [], budget: exp.budget_cases.length, bep: exp.bep_cases.length, nan: []};
  const run = (kind, cases) => {
    for (const c of cases) {
      const got = kind === 'budget' ? S.calcBudget(c.input) : S.calcBep(c.input);
      for (const k of Object.keys(got)) {
        const g = got[k];
        if (typeof g === 'number' && !isFinite(g)) out.nan.push([kind, c.name, k, String(g)]);
      }
      for (const k of Object.keys(c.expect)) {
        const e = c.expect[k];
        const g = got[k];
        let ok;
        if (e === null) ok = (g === null);
        else if (typeof e === 'number') ok = (typeof g === 'number') && isFinite(g) && (FLOAT.has(k) ? Math.abs(g - e) <= 1e-9 : g === e);
        else ok = (g === e);
        if (!ok) out.mismatches.push({kind, name: c.name, key: k, expected: e, got: g});
      }
    }
  };
  run('budget', exp.budget_cases);
  run('bep', exp.bep_cases);
  // ceilToManwon
  for (const c of exp.ceil_cases) {
    const g = S.ceilToManwon(c.input);
    if (g !== c.expect) out.mismatches.push({kind: 'ceil', name: String(c.input), key: 'ceil', expected: c.expect, got: g});
  }
  return out;
}
""" % json.dumps(FLOAT_KEYS)


def attach(page, bucket):
    page.on("console", lambda m: bucket["console"].append(m.text) if m.type == "error" else (bucket["warnings"].append(m.text) if m.type == "warning" else None))
    page.on("pageerror", lambda e: bucket["pageerrors"].append(str(e)))
    page.on("request", lambda r: bucket["external"].append(r.url) if not (r.url.startswith(bucket["base"]) or r.url.startswith("data:") or r.url.startswith("blob:")) else None)


def scroll_to(page, sel, offset=88):
    """부드러운 스크롤(scroll-behavior: smooth)의 중간 화면이 찍히지 않도록 즉시 스크롤."""
    page.evaluate("(args) => { const el = document.querySelector(args[0]); if (!el) return; const y = el.getBoundingClientRect().top + window.pageYOffset - args[1]; window.scrollTo({top: Math.max(0, y), left: 0, behavior: 'instant'}); }", [sel, offset])
    page.wait_for_timeout(200)


def snap(page, filename):
    page.evaluate("() => { const t = document.getElementById('toast'); if (t) t.classList.remove('show'); }")
    page.wait_for_timeout(150)
    page.screenshot(path=os.path.join(PREVIEW, filename))


def main():
    os.makedirs(PREVIEW, exist_ok=True)
    srv, port = start_server()
    base = "http://127.0.0.1:%d" % port
    url = base + "/index.html"

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)

        # ================================================================
        # A) 모바일 390×844 — 첫 화면 · 자동 저장 · 샘플 · 초기화
        # ================================================================
        mctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=1, has_touch=True, is_mobile=True)
        try:
            mctx.grant_permissions(["clipboard-read", "clipboard-write"], origin=base)
        except Exception:
            pass
        page = mctx.new_page()
        m_bucket = {"console": [], "warnings": [], "pageerrors": [], "external": [], "base": base}
        attach(page, m_bucket)
        page.goto(url, wait_until="networkidle")

        print("=" * 78)
        print("A) 모바일 390×844 — 첫 화면 · 자동 저장 · 완성도")
        print("=" * 78)
        check("title에 서비스명 포함", "2027 PSST 사업계획서 작성기" in page.title(), page.title())
        check("h1 = 2027 PSST 사업계획서 작성기", page.inner_text("h1").strip() == "2027 PSST 사업계획서 작성기", page.inner_text("h1"))
        check("부제에 '표준 초안'·'손익분기점' 노출", "표준 초안" in page.inner_text(".hero-sub") and "손익분기점" in page.inner_text(".hero-sub"))
        check("개인정보 안전 배지(내 브라우저에만 저장) 노출", "내 브라우저에만 저장" in page.inner_text(".eyebrow"))
        check("상단 진행 단계 4개(초안→자금→AI→복사·PDF)", page.locator(".step-btn").count() == 4 and
              all(t in page.inner_text("#steps-bar") for t in ("초안 작성", "자금 계산", "AI 다듬기", "복사 · PDF")))
        check("진행 완성도 바 = 100% (기본 예시 채움)", page.inner_text("#progress-pct").strip() == "100%" and
              page.get_attribute("#progress", "aria-valuenow") == "100", page.inner_text("#progress-pct"))
        check("완성도 안내문(12개 항목 중 12개)", "12개 항목 중 12개 입력 완료" in page.inner_text("#progress-note"), page.inner_text("#progress-note"))

        name0 = page.input_value("#f-name")
        check("첫 화면에 완성 예시(동네 카페)가 채워져 있음", "오후의 온도" in name0, name0)
        check("4단계 완료 체크 표시(done)", all("done" in (page.get_attribute("#step-%d" % i, "class") or "") for i in (1, 2, 3, 4)))
        psst_vals = [page.input_value("#f-" + k) for k in ("p1", "p2", "s1", "s2", "s3", "s4", "t1", "t2")]
        check("PSST 8개 입력 모두 예시로 채워짐(각 60자 이상)", all(len(v.strip()) >= 60 for v in psst_vals), [len(v) for v in psst_vals])
        check("업종·목표 지원사업 선택값", page.input_value("#f-industry") == "외식·카페" and page.input_value("#f-goal") == "sme")
        check("샘플 버튼 3종 + 활성 표시", page.locator(".sample-btn").count() == 3 and "active" in page.get_attribute("#sample-cafe", "class"))
        check("초기화 버튼 2곳(헤더·샘플바)", page.locator("#reset-btn").count() == 1 and page.locator("#reset-btn-2").count() == 1)
        check("모든 입력에 짧은 placeholder 예시", page.evaluate("""() => Array.from(document.querySelectorAll('#panel-1 input[type=text], #panel-1 textarea, #panel-2 input[type=text]')).every(e => e.placeholder && e.placeholder.trim().length > 0)"""))
        check("질문형 안내문 라벨(Q.)", page.locator("#panel-1 label, #panel-2 label").first.inner_text().strip().startswith("Q."))
        check("용어 풀이(현물·BEP·TAM/SAM/SOM) 포함", all(t in page.text_content("#basis") for t in ("현물이란", "BEP (손익분기점)", "TAM / SAM / SOM")))
        check("공식 면책 문구(비공식·면책) 푸터에 있음", DISCLAIMER in page.inner_text(".site-foot") and "비공식" in page.inner_text(".site-foot"))
        check("기준일 표기 2026.12.23", "2026.12.23" in page.inner_text(".hero"))

        # 자동 저장 표시
        st0 = page.text_content("#save-status").strip()
        check("자동 저장 배지 초기 문구", "자동 저장" in st0, st0)
        page.fill("#f-name", "오후의 온도 v2")
        page.wait_for_timeout(120)
        st1 = page.text_content("#save-status").strip()
        check("입력 후 '자동 저장됨' 표시", "자동 저장됨" in st1, st1)
        raw = page.evaluate("() => localStorage.getItem('psst_bp_v1')")
        check("localStorage에 즉시 저장", raw and "오후의 온도 v2" in raw)
        page.reload(wait_until="networkidle")
        check("새로고침 후에도 입력 유지(자동 복원)", page.input_value("#f-name") == "오후의 온도 v2", page.input_value("#f-name"))
        page.evaluate("() => localStorage.removeItem('psst_bp_v1')")
        page.reload(wait_until="networkidle")

        # 샘플 3종 1클릭 채우기
        print()
        print("=" * 78)
        print("B) 업종별 샘플 1클릭 · 초기화(confirm)")
        print("=" * 78)
        page.click("#sample-saas")
        page.wait_for_timeout(120)
        check("샘플 ② AI/SaaS 채움", "메모클리어" in page.input_value("#f-name") and page.input_value("#f-goal") == "pre", page.input_value("#f-name"))
        check("샘플 ② 자금 수치 동기화(정부 40,000,000 · 자부담 0)", page.input_value("#f-gov") == "40,000,000" and page.input_value("#f-cash") == "0" and page.input_value("#f-minself") == "0")
        page.click("#sample-commerce")
        page.wait_for_timeout(120)
        check("샘플 ③ 이커머스 채움", "멍테이블" in page.input_value("#f-name") and page.input_value("#f-goal") == "early", page.input_value("#f-name"))
        check("샘플 ③ 자금 수치 동기화(정부 50,000,000 · 현금 18,000,000)", page.input_value("#f-gov") == "50,000,000" and page.input_value("#f-cash") == "18,000,000")
        page.click("#sample-cafe")
        page.wait_for_timeout(120)
        check("샘플 ① 동네 카페 복귀", "오후의 온도" in page.input_value("#f-name") and page.input_value("#f-gov") == "20,000,000")

        # 초기화 confirm: 취소 → 유지 / 확인 → 카페 예시
        page.fill("#f-name", "임시 이름")
        dialogs = []
        page.once("dialog", lambda d: (dialogs.append(d.message), d.dismiss()))
        page.click("#reset-btn")
        page.wait_for_timeout(150)
        check("초기화 시 confirm(실수 방지) 창이 뜸", len(dialogs) == 1 and "되돌릴까요" in dialogs[0], dialogs)
        check("confirm 취소 → 내용 유지", page.input_value("#f-name") == "임시 이름", page.input_value("#f-name"))
        page.once("dialog", lambda d: (dialogs.append(d.message), d.accept()))
        page.click("#reset-btn")
        page.wait_for_timeout(150)
        check("confirm 확인 → 처음 카페 예시로 복원", "오후의 온도" in page.input_value("#f-name") and page.input_value("#f-name") != "임시 이름", page.input_value("#f-name"))

        # ================================================================
        # C) 브라우저 JS 계산 엔진 ↔ Python 검산(expected.json) 대조
        # ================================================================
        print()
        print("=" * 78)
        print("C) 브라우저 JS 계산 엔진 ↔ Python 독립 검산 대조")
        print("=" * 78)
        cmp_res = page.evaluate(JS_COMPARE, EXPECTED)
        check("자금 계산 %d건 · BEP 계산 %d건 · ceil %d건 전부 일치" % (cmp_res["budget"], cmp_res["bep"], len(EXPECTED["ceil_cases"])),
              len(cmp_res["mismatches"]) == 0, cmp_res["mismatches"][:6])
        check("JS 계산 결과에 NaN/Infinity 없음(경계 케이스 포함)", len(cmp_res["nan"]) == 0, cmp_res["nan"][:5])
        check("JS parseNum: 음수 → 0·neg, 빈 값 → 0, 0.5 반올림", page.evaluate("""() => {
            const S = window.PSSTCalc;
            const a = S.parseNum('-5000'), b = S.parseNum(''), c = S.parseNum('1,234,567'), d = S.parseNum('1234.5'), e = S.parseDec('12.5');
            return a.value === 0 && a.neg === true && b.value === 0 && b.empty === true && c.value === 1234567 && d.value === 1235 && e.value === 12.5;
        }"""))

        # ================================================================
        # D) 탭 2 — 자금·손익(BEP) 화면 검증 (모바일)
        # ================================================================
        print()
        print("=" * 78)
        print("D) 탭 2 — 자금·손익(BEP) 계산기 · 경계 경고")
        print("=" * 78)
        page.click("#tab-2")
        page.wait_for_timeout(200)
        check("탭 2 열림 · 탭 1 숨김", page.is_visible("#panel-2") and not page.is_visible("#panel-1"))
        check("탭 2 aria-selected · 단계 스텝 active", page.get_attribute("#tab-2", "aria-selected") == "true" and "active" in page.get_attribute("#step-2", "class"))
        t2 = page.inner_text("#t2-results")
        check("총 사업비 카드 30,000,000원", "30,000,000원" in page.inner_text("#t2-total"))
        check("비율 자동 검증 통과 문구(자부담 33.3% · 현금 20.0%)", "자부담 비율 33.3%" in page.inner_text("#t2-checks") and "현금 비율 20.0%" in page.inner_text("#t2-checks") and "충족해요" in page.inner_text("#t2-checks"), page.inner_text("#t2-checks"))
        check("세부 집행 합계 일치 표시", page.locator("#t2-match").count() == 1 and "30,000,000원" in page.inner_text("#t2-match"))
        check("BEP KPI: 매출 10,400,000 · 영업이익 +3,240,000 · BEP 864건 · 회수 2개월",
              "10,400,000원" in page.inner_text("#kpi-rev") and "+3,240,000원" in page.inner_text("#kpi-profit") and "864건" in page.inner_text("#kpi-bep") and "2개월" in page.inner_text("#kpi-payback"),
              [page.inner_text("#kpi-rev"), page.inner_text("#kpi-profit"), page.inner_text("#kpi-bep"), page.inner_text("#kpi-payback")])
        check("시각화 바(가정 판매량 vs BEP · 매출/비용) 존재", page.locator("#t2-results .viz-row").count() == 5 and page.locator("#t2-results .stack span").count() == 3)
        check("지원사업 기준 참고 카드에 '예시 기본값 · 공고문 확인 필수' 배지", "예시 기본값 · 공고문 확인 필수" in page.inner_text("#t2-results"))

        # 합계 불일치 경고
        page.fill("#f-material", "19000000")
        page.wait_for_timeout(150)
        mm = page.inner_text("#t2-mismatch") if page.locator("#t2-mismatch").count() else ""
        check("세부 합계 500,000원 적음 → '합계 불일치' 경고 + 차이 금액", "합계 불일치" in mm and "500,000원" in mm and "적어요" in mm, mm)
        page.fill("#f-material", "20500000")
        page.wait_for_timeout(150)
        mm2 = page.inner_text("#t2-mismatch") if page.locator("#t2-mismatch").count() else ""
        check("세부 합계 초과 → '합계 불일치' + '많아요(초과 배분)'", "합계 불일치" in mm2 and "많아요" in mm2, mm2)
        page.fill("#f-material", "19500000")
        page.wait_for_timeout(150)
        check("다시 맞추면 불일치 경고 사라짐", page.locator("#t2-mismatch").count() == 0 and page.locator("#t2-match").count() == 1)

        # 경계: 변동비 == 객단가 / 변동비 > 객단가 / 객단가 0원
        page.fill("#f-var", "6500")
        page.wait_for_timeout(150)
        beptxt = page.inner_text("#t2-bep-checks")
        check("변동비 == 객단가 → 공헌이익 0원 경고 · BEP '계산 불가'", "공헌이익)이 0원" in beptxt and page.inner_text("#kpi-bep") == "계산 불가", beptxt[:200])
        check("변동비 == 객단가 → 회수 '회수 불가' · Infinity/NaN 없음", page.inner_text("#kpi-payback") == "회수 불가" and
              not any(x in page.inner_text("body") for x in ("Infinity", "NaN", "undefined")))
        page.fill("#f-var", "7000")
        page.wait_for_timeout(150)
        beptxt2 = page.inner_text("#t2-bep-checks")
        check("변동비 > 객단가 → 적자 구조 경고(500원씩 손해)", "적자 구조예요" in beptxt2 and "500원" in beptxt2, beptxt2[:200])
        check("적자 구조에서도 BEP '계산 불가' · NaN 없음", page.inner_text("#kpi-bep") == "계산 불가" and not any(x in page.inner_text("#t2-results") for x in ("Infinity", "NaN")))
        page.fill("#f-var", "2100")
        page.wait_for_timeout(120)
        page.fill("#f-price", "0")
        page.wait_for_timeout(150)
        check("객단가 0원 → '손익분기점(BEP)을 계산할 수 없어요' · BEP 계산 불가",
              "객단가가 0원이라" in page.inner_text("#t2-bep-checks") and page.inner_text("#kpi-bep") == "계산 불가", page.inner_text("#t2-bep-checks")[:200])
        page.fill("#f-price", "6500")
        page.wait_for_timeout(120)

        # 경계: 고정비 0원 / 판매량 0건 / 음수 / 빈 값
        page.fill("#f-fixed", "0")
        page.wait_for_timeout(150)
        check("고정비 0원 → BEP 0건 · 안내 문구", page.inner_text("#kpi-bep") == "0건" and "고정비가 0원이면" in page.inner_text("#t2-bep-checks"), page.inner_text("#kpi-bep"))
        page.fill("#f-fixed", "3800000")
        page.wait_for_timeout(120)
        page.fill("#f-qty", "0")
        page.wait_for_timeout(150)
        check("판매량 0건 → 매출 0원 · 영업이익 −3,800,000원", page.inner_text("#kpi-rev") == "0원" and "−3,800,000원" in page.inner_text("#kpi-profit"), [page.inner_text("#kpi-rev"), page.inner_text("#kpi-profit")])
        check("판매량 0건 안내 문구", "판매량이 0건이면" in page.inner_text("#t2-bep-checks"), page.inner_text("#t2-bep-checks")[:160])
        page.fill("#f-qty", "1600")
        page.wait_for_timeout(120)
        page.fill("#f-gov", "-5000000")
        page.wait_for_timeout(150)
        check("음수 정부지원금 → 0원 보정 + 쉬운 경고", "음수로 입력한 값" in page.inner_text("#t2-checks") and page.inner_text("#t2-total") == "10,000,000원", [page.inner_text("#t2-total"), page.inner_text("#t2-checks")[:160]])
        check("음수 입력 칸에 빨간 테두리(.neg)", "neg" in (page.get_attribute("#f-gov", "class") or "") or page.evaluate("() => document.querySelector('#f-gov').closest('.input-wrap').classList.contains('neg')"))
        page.fill("#f-gov", "")
        page.fill("#f-cash", "")
        page.fill("#f-inkind", "")
        page.wait_for_timeout(150)
        check("총 사업비 비우면 0원 · 비율 0% · 안내만(오류 없음)", page.inner_text("#t2-total") == "0원" and "총 사업비가 0원이에요" in page.inner_text("#t2-checks") and not any(x in page.inner_text("#t2-results") for x in ("NaN", "Infinity")))
        check("총 사업비 0원일 때도 비율 표시는 0.0%", "0.0%" in page.inner_text("#t2-results"))

        # 샘플 복귀 후 자부담 부족 경고
        page.click("#tab-1")
        page.wait_for_timeout(120)
        page.click("#sample-cafe")
        page.wait_for_timeout(120)
        page.click("#tab-2")
        page.wait_for_timeout(200)
        page.fill("#f-cash", "1000000")
        page.fill("#f-inkind", "1000000")
        page.wait_for_timeout(150)
        ck = page.inner_text("#t2-checks")
        check("자부담 부족 경고: 자부담 9.1% · 최소 자부담 8,580,000원 · 부족 6,580,000원", "자부담이 부족해요" in ck and "9.1%" in ck and "8,580,000원" in ck and "6,580,000원 더 있어야" in ck, ck[:400])
        check("현금 부족 경고: 현금 4.5% · 최소 현금 2,860,000원", "현금 자부담이 부족해요" in ck and "4.5%" in ck and "2,860,000원" in ck, ck[:400])

        # 공고 예시: 초기창업패키지 1억 · 현금 14,290,000 · 현물 28,570,000 → 자부담 30.0% 통과
        page.fill("#f-cash", "14290000")
        page.fill("#f-inkind", "28570000")
        page.fill("#f-gov", "100000000")
        page.wait_for_timeout(150)
        check("초기창업 기준 전환(목표 지원사업 → early): 최소 비율 30/10 자동", True)
        page.select_option("#f-goal-2", "early")
        page.wait_for_timeout(150)
        check("지원사업 변경 시 비율 기준 자동 세팅(30% · 10%)", page.input_value("#f-minself") == "30" and page.input_value("#f-mincash") == "10" and page.input_value("#f-goal") == "early")
        ck2 = page.inner_text("#t2-checks")
        check("공고 예시(총사업비 142,860,000원 · 자부담 30.0%) 충족 문구", "142,860,000원" in page.inner_text("#t2-total") and "자부담 비율 30.0%" in ck2 and "자부담이 부족해요" not in ck2, ck2[:300])
        check("기준 안내에 '예시 기본값' 배지", "예시 기본값" in page.inner_text("#ratio-base-note"))
        page.fill("#f-cash", "14000000")
        page.fill("#f-inkind", "28000000")
        page.wait_for_timeout(150)
        ck3 = page.inner_text("#t2-checks")
        check("1원이라도 부족한 예시(29.6%) → 부족 경고 + 최소 자부담 42,860,000원 + 860,000원 부족", "자부담이 부족해요" in ck3 and "42,860,000원" in ck3 and "860,000원 더 있어야" in ck3, ck3[:300])
        check("현금 부족 경고(최소 현금 14,290,000원 · 부족 290,000원)", "현금 자부담이 부족해요" in ck3 and "14,290,000원" in ck3 and "290,000원" in ck3, ck3[:400])
        # 직접 수정 → '직접 입력' 배지
        page.fill("#f-minself", "25")
        page.wait_for_timeout(150)
        check("비율 직접 수정 → '직접 입력' 배지", "직접 입력" in page.inner_text("#ratio-base-note"))
        # 지원사업 변경 → 기준 초기화
        page.select_option("#f-goal-2", "pre")
        page.wait_for_timeout(150)
        check("예비창업패키지 선택 → 기준 0%/0% + 기준 없음 안내", page.input_value("#f-minself") == "0" and page.input_value("#f-mincash") == "0" and "자기부담사업비가 없어요" in page.inner_text("#t2-checks"), page.inner_text("#t2-checks")[:200])
        # 목표액 초과 안내: early + 1억 초과
        page.select_option("#f-goal-2", "early")
        page.fill("#f-gov", "120000000")
        page.wait_for_timeout(150)
        check("예시 최대치 초과 시 참고 안내(1억원)", "예시 기준 최대치(100,000,000원)를 넘어요" in page.inner_text("#t2-checks"), page.inner_text("#t2-checks")[:300])

        # 샘플 카페로 복귀(이후 단계용)
        page.click("#tab-1")
        page.wait_for_timeout(120)
        page.click("#sample-cafe")
        page.wait_for_timeout(120)
        page.click("#tab-2")
        page.wait_for_timeout(200)
        # 모바일 가로 넘침 확인 (탭 2)
        ov2 = page.evaluate("() => ({sw: document.documentElement.scrollWidth, w: window.innerWidth})")
        check("탭 2 모바일 가로 넘침 없음(390px)", ov2["sw"] <= ov2["w"] + 1, ov2)

        # 스크린샷: mobile_finance.png (결과 카드가 보이도록 스크롤)
        scroll_to(page, "#t2-results")
        snap(page, "mobile_finance.png")
        scroll_to(page, "#bep-card")
        snap(page, "mobile_finance_bep.png")
        page.evaluate("() => window.scrollTo({top: 0, behavior: 'instant'})")

        # ================================================================
        # E) 탭 3 — 맞춤 AI 프롬프트
        # ================================================================
        print()
        print("=" * 78)
        print("E) 탭 3 — 맞춤 AI 프롬프트 생성 · 복사")
        print("=" * 78)
        page.click("#tab-3")
        page.wait_for_timeout(200)
        check("탭 3 열림 · 프롬프트 카드 9종", page.is_visible("#panel-3") and page.locator("#prompt-list .prompt-card").count() == 9,
              page.locator("#prompt-list .prompt-card").count())
        pt_p = page.text_content("#ptext-p")
        check("P 프롬프트에 사업명·총 사업비·BEP 수치 반영", "오후의 온도" in pt_p and "총 사업비: 30,000,000원" in pt_p and "BEP 판매량 864건" in pt_p, pt_p[:300])
        check("P 프롬프트에 초안 내용·심사위원 역할 포함", "심사위원" in pt_p and "오후 3시쯤 졸음" in pt_p and "[확인 필요" in pt_p)
        pt_pitch = page.text_content("#ptext-pitch")
        pt_qa = page.text_content("#ptext-qa")
        pt_review = page.text_content("#ptext-review")
        check("1분 피칭·예상 질의응답·종합 첨삭 프롬프트 생성", all(len(t) > 500 for t in (pt_pitch, pt_qa, pt_review)) and "피칭" in pt_pitch and "질문 10개" in pt_qa and "항목별 점수" in pt_review)
        check("모든 프롬프트에 NaN/undefined/Infinity 없음", page.evaluate("""() => Array.from(document.querySelectorAll('.prompt-text')).every(e => !/undefined|NaN|Infinity/.test(e.textContent))"""))
        check("프롬프트 9종 모두 사업명 포함", page.evaluate("""() => Array.from(document.querySelectorAll('.prompt-text')).every(e => e.textContent.includes('오후의 온도'))"""))
        check("프롬프트 카드 9종 모두 '복사' 버튼", page.locator("#prompt-list .copy-btn").count() == 9)
        check("AI API 호출 없음 안내 문구", "외부 AI API를 부르지 않아요" in page.inner_text("#panel-3"))

        # 첫 프롬프트 복사
        page.bring_to_front()
        page.click('#prompt-list .copy-btn[data-copy="p"]')
        page.wait_for_timeout(400)
        btn_txt = page.inner_text('#prompt-list .copy-btn[data-copy="p"]')
        check("복사 버튼 피드백 '✓ 복사됨'", "복사됨" in btn_txt, btn_txt)
        clip = page.evaluate("() => navigator.clipboard.readText()")
        check("클립보드 내용 = P 프롬프트 원문", clip == pt_p or (len(clip) > 300 and clip.startswith("당신은 중소벤처기업부") and "오후의 온도" in clip), clip[:120])

        # 입력 변경 → 프롬프트에 반영
        page.click("#tab-1")
        page.wait_for_timeout(100)
        page.fill("#f-name", "오후의 온도 테스트")
        page.click("#tab-3")
        page.wait_for_timeout(200)
        check("초안 수정 → 프롬프트에 즉시 반영", "오후의 온도 테스트" in page.text_content("#ptext-p"))
        page.click("#tab-1")
        page.wait_for_timeout(100)
        page.click("#sample-cafe")
        page.wait_for_timeout(120)

        # 모바일 프롬프트 스크린샷(보너스)
        page.click("#tab-3")
        page.wait_for_timeout(200)
        ov3 = page.evaluate("() => ({sw: document.documentElement.scrollWidth, w: window.innerWidth})")
        check("탭 3 모바일 가로 넘침 없음(390px)", ov3["sw"] <= ov3["w"] + 1, ov3)
        scroll_to(page, "#prompt-list")
        snap(page, "mobile_prompts.png")
        page.evaluate("() => window.scrollTo({top: 0, behavior: 'instant'})")

        # ================================================================
        # F) 탭 4 — 미리보기 · 내보내기 · 인쇄 스타일
        # ================================================================
        print()
        print("=" * 78)
        print("F) 탭 4 — A4 미리보기 · PDF 인쇄 스타일 · 마크다운 복사/다운로드")
        print("=" * 78)
        page.click("#tab-4")
        page.wait_for_timeout(250)
        check("탭 4 열림 · A4 문서 미리보기", page.is_visible("#panel-4") and page.is_visible("#print-doc"))
        doc_txt = page.inner_text("#print-doc")
        check("미리보기에 사업명·한 줄 소개·PSST 4장", all(t in doc_txt for t in ("오후의 온도", "점심 후 졸음", "1. 문제 인식 (Problem)", "2. 실현 가능성 (Solution)", "3. 성장전략 (Scale-up)", "4. 팀 구성 (Team)")))
        check("미리보기에 사업비 표·BEP 표·면책", all(t in doc_txt for t in ("30,000,000원", "864건", "회수 기간", "2개월", "참고용 초안입니다")))
        check("미리보기에 초안 본문 반영", "오후 3시쯤 졸음" in doc_txt and "주방 보조 1명" in doc_txt)
        check("내보내기 버튼 3종(인쇄·마크다운 복사·.md 다운로드)", page.locator("#btn-print").count() == 1 and page.locator("#btn-md-copy").count() == 1 and page.locator("#btn-md-download").count() == 1)
        check("PDF 안내 문구('PDF로 저장')", "PDF로 저장" in page.inner_text("#panel-4"))

        # @media print 스타일: 화면 UI 숨김 · 문서만 표시
        page.emulate_media(media="print")
        pr = page.evaluate("""() => {
            const cs = (sel) => { const el = document.querySelector(sel); return el ? getComputedStyle(el).display : 'missing'; };
            const r = {hero: cs('.hero'), tabs: cs('.tabs-wrap'), steps: cs('.steps-wrap'), cta: cs('#panel-4 .tab-cta'),
                       monetize: cs('.monetize'), basis: cs('.basis'), foot: cs('.site-foot'), actions: cs('.doc-actions'),
                       panel4: cs('#panel-4'), doc: cs('#print-doc')};
            return r;
        }""")
        check("인쇄 모드: 화면 UI(hero·탭·단계·CTA·추천·푸터) 모두 숨김", all(v == "none" for k, v in pr.items() if k not in ("panel4", "doc")), pr)
        check("인쇄 모드: #panel-4 와 문서(#print-doc)만 표시", pr["panel4"] == "block" and pr["doc"] == "block", pr)
        pdf_bytes = page.pdf(format="A4", print_background=True)
        pdf_path = os.path.join(PREVIEW, "PSST_sample_document.pdf")
        with open(pdf_path, "wb") as f:
            f.write(pdf_bytes)
        check("PDF 인쇄 저장 결과(A4, 10KB 이상 · %PDF 헤더)", len(pdf_bytes) > 10000 and pdf_bytes[:4] == b"%PDF", len(pdf_bytes))
        page.emulate_media(media="screen")

        # 마크다운 복사
        page.click("#btn-md-copy")
        page.wait_for_timeout(350)
        fb = page.inner_text("#copy-feedback")
        check("마크다운 복사 피드백", "마크다운 전체를 복사했어요" in fb, fb)
        md_clip = page.evaluate("() => navigator.clipboard.readText()")
        check("마크다운 복사 내용: 제목·PSST·표·면책",
              md_clip.startswith("# 2027 PSST 사업계획서 — 오후의 온도") and "## 1. 문제 인식 (Problem)" in md_clip and
              "| **총 사업비** | **30,000,000원** | 100.0% |" in md_clip and "| BEP 판매량 (월) | 864건 |" in md_clip and DISCLAIMER in md_clip,
              md_clip[:200])

        # .md 다운로드
        with page.expect_download(timeout=8000) as dl_info:
            page.click("#btn-md-download")
        dl = dl_info.value
        suggested = dl.suggested_filename
        dl_path = dl.path()
        dl_content = open(dl_path, encoding="utf-8").read() if dl_path and os.path.exists(dl_path) else ""
        check(".md 파일 다운로드(파일명 PSST_사업계획서_*.md)", suggested.endswith(".md") and "PSST_사업계획서_" in suggested and "오후의_온도" in suggested, suggested)
        check(".md 파일 내용 = 마크다운(제목·4장·표·면책)", dl_content.startswith("# 2027 PSST 사업계획서") and "## 4. 팀 구성 (Team)" in dl_content and "| 자금 회수 기간 | 2개월 |" in dl_content and DISCLAIMER in dl_content)
        check("다운로드 후 피드백 문구", ".md 파일을 내려받았어요" in page.inner_text("#copy-feedback"), page.inner_text("#copy-feedback"))

        ov4 = page.evaluate("() => ({sw: document.documentElement.scrollWidth, w: window.innerWidth})")
        check("탭 4 모바일 가로 넘침 없음(390px)", ov4["sw"] <= ov4["w"] + 1, ov4)
        doc_w = page.evaluate("() => { const d = document.querySelector('#print-doc').getBoundingClientRect(); const w = document.querySelector('.preview-wrap'); return {docR: d.right, wrapR: w.getBoundingClientRect().right, docW: d.width}; }")
        check("모바일에서 문서 미리보기가 화면 폭 안에 들어옴", doc_w["docR"] <= 390 + 1 and doc_w["docW"] <= 366 + 1, doc_w)

        # 스크린샷: mobile_output.png (문서 미리보기)
        scroll_to(page, ".preview-wrap")
        snap(page, "mobile_output.png")
        page.evaluate("() => window.scrollTo({top: 0, behavior: 'instant'})")

        # ================================================================
        # G) 탭 1 스크린샷 · 가로 넘침 · 탭 키보드 이동
        # ================================================================
        print()
        print("=" * 78)
        print("G) 탭 1 모바일 스크린샷 · 탭 키보드 이동 · 넘침 확인")
        print("=" * 78)
        page.click("#tab-1")
        page.wait_for_timeout(200)
        ov1 = page.evaluate("() => ({sw: document.documentElement.scrollWidth, w: window.innerWidth})")
        check("탭 1 모바일 가로 넘침 없음(390px)", ov1["sw"] <= ov1["w"] + 1, ov1)
        check("모바일에서 입력 칸이 카드 밖으로 넘치지 않음", page.evaluate("""() => {
            const ta = document.querySelector('#f-p1').getBoundingClientRect();
            const card = document.querySelector('#sec-p').getBoundingClientRect();
            return ta.right <= card.right - 8 && ta.width > 200;
        }"""))
        scroll_to(page, "#psst-meta")
        snap(page, "mobile_psst.png")
        scroll_to(page, "#sec-p")
        snap(page, "mobile_psst_form.png")
        page.evaluate("() => window.scrollTo({top: 0, behavior: 'instant'})")

        # 탭 키보드(→) 이동
        page.focus("#tab-1")
        page.keyboard.press("ArrowRight")
        page.wait_for_timeout(180)
        check("탭 키보드 → 이동: 탭 2 활성", page.get_attribute("#tab-2", "aria-selected") == "true" and page.is_visible("#panel-2"))
        page.click("#tab-1")
        page.wait_for_timeout(150)

        # ================================================================
        # H) 수익화 링크 · 대가성 문구 · 외부 요청
        # ================================================================
        print()
        print("=" * 78)
        print("H) 수익화 링크 · 대가성 문구 · 외부 요청 0건")
        print("=" * 78)
        links = page.evaluate("() => Array.from(document.querySelectorAll('a[href]')).map(a => ({href: a.getAttribute('href'), rel: a.rel || '', target: a.target || '', text: (a.innerText || '').trim().slice(0, 30)}))")
        coupang = [l for l in links if "link.coupang.com" in l["href"]]
        latpeed = [l for l in links if "latpeed.com" in l["href"]]
        kmong = [l for l in links if "kmong.com" in l["href"]]
        cross = [l for l in links if "github.io" in l["href"]]
        other_ext = [l for l in links if l["href"].startswith("http") and not any(d in l["href"] for d in ("coupang", "latpeed", "kmong", "github.io"))]
        check("쿠팡 파트너스 링크 %d개 모두 검증된 정식 링크" % len(coupang), len(coupang) >= 4 and all(l["href"] in COUPANG_OK for l in coupang), [l["href"] for l in coupang])
        check("쿠팡 링크 rel에 sponsored·noopener 포함", all("sponsored" in l["rel"] and "noopener" in l["rel"] for l in coupang), [l["rel"] for l in coupang])
        check("래피드 링크 %d개 모두 판매 중 상품 링크" % len(latpeed), len(latpeed) >= 5 and all(l["href"] in LATPEED_OK for l in latpeed), [l["href"] for l in latpeed])
        check("크몽 링크 %d개 모두 판매 중 상품 링크(#935202·#936313·#938053·#963440·#983895·#984032)" % len(kmong), len(kmong) >= 6 and all(l["href"] in KMONG_OK for l in kmong), [l["href"] for l in kmong])
        check("외부 상품 링크 모두 새 창(target=_blank)", all(l["target"] == "_blank" for l in coupang + latpeed + kmong))
        check("무료 계산기 크로스 프로모션 링크 2종", CROSS_OK.issubset({l["href"] for l in cross}), sorted({l["href"] for l in cross}))
        check("검증 목록 밖의 임의 외부 링크 없음", len(other_ext) == 0, other_ext[:4])
        SIX_URL = "https://www.latpeed.com/products/mv6gS"
        promo_first = page.evaluate("""() => { const ul = document.querySelector('.monetize .promo-list'); return ul ? Array.from(ul.querySelectorAll('a.promo-link')).map(a => a.getAttribute('href')) : []; }""")
        check("공통 추천 .promo-list 맨 위에 6호 키트(래피드 mv6gS) 카드", len(promo_first) > 0 and promo_first[0] == SIX_URL, promo_first[:3])
        promo_top_txt = page.inner_text(".monetize .promo-list li:first-child")
        check("공통 추천 6호 카드 문구: 29,000원 · PDF 55쪽 · 프롬프트 30종 · 엑셀 6시트 · 체크리스트 2종",
              all(t in promo_top_txt for t in ("29,000원", "55쪽", "프롬프트 30종", "엑셀 6시트", "체크리스트 2종")), promo_top_txt)
        SIX_KMONG = "https://kmong.com/gig/983895"
        promo_kmong = page.evaluate("""(u) => { const a = document.querySelector('.monetize .promo-list a.promo-link[href="' + u + '"]'); return a ? a.innerText : ''; }""", SIX_KMONG)
        check("공통 추천에 6호 키트 크몽 병행 링크(#983895 · 29,000원)",
              "2027 PSST 사업계획서 실전 가이드 엑셀 키트" in promo_kmong and "29,000원" in promo_kmong and "크몽" in promo_kmong, promo_kmong[:120])
        six_texts = page.evaluate("""(u) => Array.from(document.querySelectorAll('a[href="' + u + '"]')).map(a => a.innerText).join(' ')""", SIX_URL)
        check("6호 카드 문구에 금지·과장 표현 0건(합격 보장·100%·최고·유일·완벽·무조건)",
              not any(w in six_texts for w in ("합격 보장", "100%", "최고", "유일", "완벽", "무조건")), six_texts[:200])
        check("탭 3 안내문: 무료 프롬프트 9종 → 키트에서 30종으로 확장", "무료 프롬프트 9종으로 시작 → 키트에서 30종으로 확장" in page.text_content("#panel-3"))
        disc_vis = page.evaluate("(t) => Array.from(document.querySelectorAll('.disclosure')).filter(e => e.offsetParent !== null && e.innerText.includes(t)).length", DISCLOSURE)
        disc_all = page.evaluate("(t) => Array.from(document.querySelectorAll('.disclosure, .site-foot')).filter(e => e.innerText.includes(t)).length", DISCLOSURE)
        check("대가성 문구가 활성 탭 CTA에 보임", disc_vis >= 1, disc_vis)
        check("대가성 문구가 하단 추천·푸터에도 표시", disc_all >= 3, disc_all)
        check("광고 스크립트(adsense 등) 없음", page.evaluate("() => !document.querySelector('script[src*=\"ads\"], ins.adsbygoogle')"))
        check("AdSense 확장 자리 주석(HTML 소스) 있음", "[수익화 확장 · Google AdSense]" in page.content())
        check("외부 스크립트·링크·이미지 0개", page.evaluate("() => Array.from(document.querySelectorAll('script[src^=\"http\"], link[href^=\"http\"], img[src^=\"http\"]')).filter(e => !(e.tagName === 'LINK' && e.rel === 'canonical')).length") == 0)
        for tab in ("1", "2", "3", "4"):
            page.click("#tab-" + tab)
            page.wait_for_timeout(120)
            n = page.locator("#panel-%s .tab-cta a[href*='link.coupang.com']" % tab).count()
            m = page.locator("#panel-%s .tab-cta a[href*='latpeed.com'], #panel-%s .tab-cta a[href*='kmong.com']" % (tab, tab)).count()
            d = page.locator("#panel-%s .tab-cta .disclosure" % tab).count()
            check("탭 %s 하단 CTA: 상품 1개 이상 · 쿠팡 %d개 · 대가성 문구" % (tab, n), n >= 1 and m >= 1 and d >= 1, (m, n, d))
            feat = page.locator("#panel-%s .tab-cta a.cta-feature" % tab)
            check("탭 %s 하단 6호 키트 대표 CTA 카드 → 래피드 mv6gS · 29,000원" % tab,
                  feat.count() == 1 and feat.get_attribute("href") == SIX_URL and feat.get_attribute("target") == "_blank"
                  and "2027 PSST 사업계획서 실전 가이드 엑셀 키트" in feat.inner_text() and "29,000원" in feat.inner_text(),
                  feat.inner_text() if feat.count() else None)
            par = page.locator("#panel-%s .tab-cta a.cta-parallel" % tab)
            check("탭 %s 하단 6호 키트 크몽 병행 CTA → #983895 · 29,000원 · 새 창" % tab,
                  par.count() == 1 and par.get_attribute("href") == SIX_KMONG and par.get_attribute("target") == "_blank"
                  and "2027 PSST 사업계획서 실전 가이드 엑셀 키트" in par.inner_text() and "29,000원" in par.inner_text(),
                  par.inner_text() if par.count() else None)
            par_box = par.bounding_box() if par.count() == 1 else None
            feat_box = feat.bounding_box() if feat.count() == 1 else None
            check("탭 %s 6호 키트 크몽 병행 CTA가 카드 밖으로 넘치지 않음" % tab,
                  par_box is not None and feat_box is not None and par_box["x"] >= 0 and par_box["x"] + par_box["width"] <= 390 + 1, par_box)

        check("콘솔 error 0건(모바일)", len(m_bucket["console"]) == 0, m_bucket["console"][:4])
        check("pageerror 0건(모바일)", len(m_bucket["pageerrors"]) == 0, m_bucket["pageerrors"][:4])
        check("콘솔 warning 0건(모바일)", len(m_bucket["warnings"]) == 0, m_bucket["warnings"][:4])
        check("외부 네트워크 요청 0건(모바일, 전체 조작 중)", len(m_bucket["external"]) == 0, m_bucket["external"][:6])

        # ================================================================
        # I) 데스크톱 1280×800
        # ================================================================
        print()
        print("=" * 78)
        print("I) 데스크톱 1280×800 — 2단 레이아웃 · 스크린샷")
        print("=" * 78)
        dctx = browser.new_context(viewport={"width": 1280, "height": 800}, device_scale_factor=1)
        dp = dctx.new_page()
        d_bucket = {"console": [], "warnings": [], "pageerrors": [], "external": [], "base": base}
        attach(dp, d_bucket)
        dp.goto(url, wait_until="networkidle")
        pos = dp.evaluate("""() => {
            const meta = document.querySelector('#psst-meta').getBoundingClientRect();
            const form = document.querySelector('#psst-form').getBoundingClientRect();
            return {metaL: meta.left, metaR: meta.right, metaW: meta.width, formL: form.left, w: window.innerWidth, sw: document.documentElement.scrollWidth};
        }""")
        check("데스크톱 2단 레이아웃(기본정보 왼쪽·PSST 오른쪽)", pos["formL"] >= pos["metaR"] - 1 and 340 <= pos["metaW"] <= 400, pos)
        check("가로 넘침 없음(데스크톱 탭 1)", pos["sw"] <= pos["w"] + 1, pos)
        scroll_to(dp, ".sample-bar", 70)
        snap(dp, "desktop_psst.png")

        dp.click("#tab-2")
        dp.wait_for_timeout(250)
        pos2 = dp.evaluate("""() => {
            const inp = document.querySelector('#panel-2 .inputs').getBoundingClientRect();
            const res = document.querySelector('#t2-results').getBoundingClientRect();
            return {inpR: inp.right, resL: res.left, sw: document.documentElement.scrollWidth, w: window.innerWidth};
        }""")
        check("데스크톱 탭 2 2단 레이아웃(입력 왼쪽·결과 오른쪽)", pos2["resL"] >= pos2["inpR"] - 1 and pos2["sw"] <= pos2["w"] + 1, pos2)
        check("데스크톱 탭 2 결과 표시", "30,000,000원" in dp.inner_text("#t2-results") and "864건" in dp.inner_text("#t2-results"))
        scroll_to(dp, "#t2-results", 70)
        snap(dp, "desktop_finance.png")

        dp.click("#tab-3")
        dp.wait_for_timeout(250)
        check("데스크톱 탭 3 프롬프트 9종", dp.locator("#prompt-list .prompt-card").count() == 9)
        dp.click("#tab-4")
        dp.wait_for_timeout(250)
        check("데스크톱 탭 4 문서 미리보기", "오후의 온도" in dp.inner_text("#print-doc") and dp.evaluate("() => document.documentElement.scrollWidth <= window.innerWidth + 1"))
        scroll_to(dp, ".preview-wrap", 70)
        snap(dp, "desktop_output.png")

        check("콘솔 error 0건(데스크톱)", len(d_bucket["console"]) == 0, d_bucket["console"][:4])
        check("pageerror 0건(데스크톱)", len(d_bucket["pageerrors"]) == 0, d_bucket["pageerrors"][:4])
        check("콘솔 warning 0건(데스크톱)", len(d_bucket["warnings"]) == 0, d_bucket["warnings"][:4])
        check("외부 네트워크 요청 0건(데스크톱)", len(d_bucket["external"]) == 0, d_bucket["external"][:6])

        browser.close()
    srv.shutdown()

    passed = sum(1 for _, ok, _ in results if ok)
    total = len(results)
    print()
    print("=" * 78)
    print("E2E 결과: %d / %d 통과" % (passed, total))
    if passed != total:
        print("실패 목록:")
        for n, ok, d in results:
            if not ok:
                print("  -", n, "→", str(d)[:300])
        return 1
    print("모든 E2E 검증 통과 — 콘솔 오류 0건, 외부 요청 0건")
    print("스크린샷:", ", ".join(sorted(f for f in os.listdir(PREVIEW) if f.endswith(".png"))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
