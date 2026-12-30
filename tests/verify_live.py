#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
라이브(GitHub Pages) 배포 검증 — https://foreverha13-hub.github.io/business-plan-psst/

- HTTP 200 · HTTPS 확인 (실제 Chromium 응답 기준)
- 모바일 390×844 / 데스크톱 1280×800 에서 로드
- 콘솔 error · pageerror · 실패 요청 0건 · 외부(타 도메인) 요청 0건
- 4탭 전환 · 샘플 3종 전환 · BEP 계산(총 사업비 30,000,000원 · BEP 864건 · 회수 2개월)
- 수익화 링크(쿠팡 파트너스·래피드·크몽) 및 대가성 문구 정상 노출
- 스크린샷: work/business-plan-webapp/live_mobile_v2.png, live_desktop_v2.png (+ 6호 추천 영역 live_*_promo_v2.png)

실행:
  LD_LIBRARY_PATH=/workspace/.syslibs/usr/lib/x86_64-linux-gnu:/workspace/.syslibs/lib/x86_64-linux-gnu \\
  PYTHONPATH=/workspace/.pylib python3 tests/verify_live.py
"""
import os
import sys

from playwright.sync_api import sync_playwright

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIVE_URL = "https://foreverha13-hub.github.io/business-plan-psst/"
ALLOWED_HOST = "foreverha13-hub.github.io"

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

results = []


def check(name, cond, detail=""):
    results.append((name, bool(cond), detail))
    print(("  PASS  " if cond else "  FAIL  ") + name + ("" if cond else ("  → " + str(detail)[:500])))
    return bool(cond)


def new_state():
    return {
        "console_errors": [], "console_warnings": [], "page_errors": [],
        "failed_requests": [], "bad_responses": [], "responses": [],
        "external_requests": [],
    }


def attach_listeners(page, state):
    def on_console(m):
        if m.type == "error":
            state["console_errors"].append(m.text)
        elif m.type == "warning":
            state["console_warnings"].append(m.text)

    page.on("console", on_console)
    page.on("pageerror", lambda e: state["page_errors"].append(str(e)))
    page.on("requestfailed", lambda r: state["failed_requests"].append(f"{r.url} :: {r.failure}"))

    def on_response(r):
        if r.status >= 400:
            state["bad_responses"].append(f"{r.status} {r.url}")
        state["responses"].append((r.status, r.url))

    page.on("response", on_response)

    def on_request(r):
        u = r.url
        if u.startswith("data:") or u.startswith("blob:"):
            return
        host = u.split("/")[2] if "://" in u else ""
        if host != ALLOWED_HOST:
            state["external_requests"].append(u)

    page.on("request", on_request)


def scroll_to(page, selector, offset=88):
    page.evaluate(
        """(args) => {
            const el = document.querySelector(args[0]);
            if (!el) return;
            const y = el.getBoundingClientRect().top + window.pageYOffset - args[1];
            window.scrollTo({top: Math.max(0, y), left: 0, behavior: 'instant'});
        }""",
        [selector, offset],
    )
    page.wait_for_timeout(200)


def check_links(page, label):
    links = page.evaluate(
        "() => Array.from(document.querySelectorAll('a[href]')).map(a => ({"
        "href: a.getAttribute('href'), rel: a.rel || '', target: a.target || '', "
        "text: (a.innerText || '').trim().slice(0, 30)}))"
    )
    coupang = [l for l in links if "link.coupang.com" in l["href"]]
    latpeed = [l for l in links if "latpeed.com" in l["href"]]
    kmong = [l for l in links if "kmong.com" in l["href"]]
    cross = [l for l in links if "github.io" in l["href"]]
    other = [l for l in links if l["href"].startswith("http") and not any(d in l["href"] for d in ("coupang", "latpeed", "kmong", "github.io"))]
    check(f"[{label}] 쿠팡 파트너스 링크 {len(coupang)}개 모두 검증된 정식 링크",
          len(coupang) >= 4 and all(l["href"] in COUPANG_OK for l in coupang), [l["href"] for l in coupang])
    check(f"[{label}] 쿠팡 링크 rel에 sponsored·noopener 포함 · 새 창",
          all("sponsored" in l["rel"] and "noopener" in l["rel"] and l["target"] == "_blank" for l in coupang),
          [(l["rel"], l["target"]) for l in coupang])
    check(f"[{label}] 래피드 링크 {len(latpeed)}개 모두 판매 중 상품 링크 · 새 창",
          len(latpeed) >= 5 and all(l["href"] in LATPEED_OK and l["target"] == "_blank" for l in latpeed),
          [l["href"] for l in latpeed])
    check(f"[{label}] 크몽 링크 {len(kmong)}개 모두 판매 중 상품 링크 · 새 창",
          len(kmong) >= 6 and all(l["href"] in KMONG_OK and l["target"] == "_blank" for l in kmong),
          [l["href"] for l in kmong])
    check(f"[{label}] 무료 계산기 크로스 프로모션 링크 2종", CROSS_OK.issubset({l["href"] for l in cross}),
          sorted({l["href"] for l in cross}))
    check(f"[{label}] 검증 목록 밖의 임의 외부 링크 없음", len(other) == 0, other[:4])
    SIX_URL = "https://www.latpeed.com/products/mv6gS"
    promo_first = page.evaluate("""() => { const ul = document.querySelector('.monetize .promo-list'); return ul ? Array.from(ul.querySelectorAll('a.promo-link')).map(a => a.getAttribute('href')) : []; }""")
    check(f"[{label}] 공통 추천 맨 위에 6호 키트(래피드 mv6gS) 카드", len(promo_first) > 0 and promo_first[0] == SIX_URL, promo_first[:3])
    promo_top = page.inner_text(".monetize .promo-list li:first-child")
    check(f"[{label}] 6호 카드 문구(29,000원 · PDF 55쪽 · 프롬프트 30종 · 엑셀 6시트 · 체크리스트 2종)",
          all(t in promo_top for t in ("29,000원", "55쪽", "프롬프트 30종", "엑셀 6시트", "체크리스트 2종")), promo_top)
    six_texts = page.evaluate("""(u) => Array.from(document.querySelectorAll('a[href="' + u + '"]')).map(a => a.innerText).join(' ')""", SIX_URL)
    check(f"[{label}] 6호 카드 금지·과장 표현 0건",
          not any(w in six_texts for w in ("합격 보장", "100%", "최고", "유일", "완벽", "무조건")), six_texts[:200])
    check(f"[{label}] 외부 스크립트·스타일·이미지 0개",
          page.evaluate("() => Array.from(document.querySelectorAll('script[src^=\"http\"], link[href^=\"http\"], img[src^=\"http\"]')).filter(e => !(e.tagName === 'LINK' && e.rel === 'canonical')).length") == 0)
    disc_all = page.evaluate(
        "(t) => Array.from(document.querySelectorAll('.disclosure, .site-foot')).filter(e => e.innerText.includes(t)).length",
        DISCLOSURE,
    )
    check(f"[{label}] 대가성 문구가 하단 추천·푸터에 표시", disc_all >= 3, disc_all)
    # 각 탭 하단 CTA에 보이는 링크 + 대가성 문구
    for tab in ("1", "2", "3", "4"):
        page.click("#tab-" + tab)
        page.wait_for_timeout(200)
        vc = page.locator(f"#panel-{tab} .tab-cta a[href*='link.coupang.com']:visible").count()
        vl = page.locator(f"#panel-{tab} .tab-cta a[href*='latpeed.com']:visible, #panel-{tab} .tab-cta a[href*='kmong.com']:visible").count()
        vd = page.locator(f"#panel-{tab} .tab-cta .disclosure:visible").filter(has_text=DISCLOSURE).count()
        check(f"[{label}] 탭 {tab} 화면에 보이는 CTA: 쿠팡 {vc}개 · 래피드/크몽 {vl}개 · 대가성 문구 {vd}개",
              vc >= 1 and vl >= 1 and vd >= 1, (vc, vl, vd))
        feat = page.locator(f"#panel-{tab} .tab-cta a.cta-feature:visible")
        check(f"[{label}] 탭 {tab} 6호 키트 대표 CTA 카드 → 래피드 mv6gS",
              feat.count() == 1 and feat.get_attribute("href") == SIX_URL and "2027 PSST 사업계획서 실전 가이드 엑셀 키트" in feat.inner_text(),
              feat.inner_text()[:80] if feat.count() else None)
        par = page.locator(f"#panel-{tab} .tab-cta a.cta-parallel:visible")
        check(f"[{label}] 탭 {tab} 6호 키트 크몽 병행 CTA → #983895 · 29,000원",
              par.count() == 1 and par.get_attribute("href") == "https://kmong.com/gig/983895" and par.get_attribute("target") == "_blank"
              and "2027 PSST 사업계획서 실전 가이드 엑셀 키트" in par.inner_text() and "29,000원" in par.inner_text(),
              par.inner_text()[:80] if par.count() else None)
    page.click("#tab-1")
    page.wait_for_timeout(200)


def main():
    print("라이브 URL:", LIVE_URL)
    rc = 0
    with sync_playwright() as p:
        browser = p.chromium.launch()

        # ---------------- 모바일 390×844 ----------------
        print("=" * 78)
        print("모바일 390×844 (Chromium)")
        print("=" * 78)
        mstate = new_state()
        ctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2)
        page = ctx.new_page()
        attach_listeners(page, mstate)

        resp = page.goto(LIVE_URL, wait_until="networkidle")
        page.evaluate("() => { try { localStorage.clear(); } catch(e){} }")
        page.reload(wait_until="networkidle")

        check("모바일 메인 문서 HTTPS 200 응답",
              bool(resp) and resp.status == 200 and resp.url.startswith("https://"),
              (resp.status if resp else None, resp.url if resp else None))
        assets = {u.split("/")[-1]: s for s, u in mstate["responses"] if u.startswith(LIVE_URL)}
        check("핵심 자산(app.js·styles.css) 200 로드",
              assets.get("app.js") == 200 and assets.get("styles.css") == 200,
              {k: assets.get(k) for k in ("app.js", "styles.css", "index.html")})
        check("페이지 제목에 서비스명 포함", "2027 PSST 사업계획서 작성기" in page.title(), page.title())
        check("h1 = 2027 PSST 사업계획서 작성기", page.inner_text("h1").strip() == "2027 PSST 사업계획서 작성기", page.inner_text("h1"))
        check("탭 1 활성 · 초기 예시(동네 카페) 로드", page.get_attribute("#tab-1", "aria-selected") == "true" and "오후의 온도" in page.input_value("#f-name"))
        check("자동 저장 표시", "자동 저장" in page.text_content("#save-status"), page.text_content("#save-status"))
        check("입력값 안내(내 브라우저에만 저장) 표시", "내 브라우저에만 저장" in page.inner_text(".eyebrow"))
        check("가로 넘침 없음(모바일·탭 1)",
              page.evaluate("() => document.documentElement.scrollWidth <= window.innerWidth + 1"),
              page.evaluate("() => [document.documentElement.scrollWidth, window.innerWidth]"))

        # ---- 4탭 전환 ----
        print()
        print("4탭 전환")
        for tab, marker in (("1", "#psst-form"), ("2", "#t2-results"), ("3", "#prompt-list"), ("4", "#print-doc")):
            page.click("#tab-" + tab)
            page.wait_for_timeout(200)
            ok = (page.is_visible(f"#panel-{tab}") and page.get_attribute("#tab-" + tab, "aria-selected") == "true"
                  and page.locator(marker).count() >= 1 and page.locator(marker).first.is_visible())
            check(f"탭 {tab} 열림 · aria-selected · 핵심 영역 표시", ok)
            other_visible = [t for t in ("1", "2", "3", "4") if t != tab and page.is_visible(f"#panel-{t}")]
            check(f"탭 {tab} 열림 시 다른 탭 패널 숨김", len(other_visible) == 0, other_visible)
        page.click("#tab-1")
        page.wait_for_timeout(200)

        # ---- 샘플 3종 전환 ----
        print()
        print("샘플 3종 전환")
        page.click("#sample-saas")
        page.wait_for_timeout(200)
        check("샘플 ② AI/SaaS 전환(메모클리어 · pre)", "메모클리어" in page.input_value("#f-name") and page.input_value("#f-goal") == "pre",
              page.input_value("#f-name"))
        check("샘플 ② 자금 수치 동기화(정부 40,000,000 · 현금 0)", page.input_value("#f-gov") == "40,000,000" and page.input_value("#f-cash") == "0",
              (page.input_value("#f-gov"), page.input_value("#f-cash")))
        page.click("#sample-commerce")
        page.wait_for_timeout(200)
        check("샘플 ③ 이커머스 전환(멍테이블 · early)", "멍테이블" in page.input_value("#f-name") and page.input_value("#f-goal") == "early",
              page.input_value("#f-name"))
        check("샘플 ③ 자금 수치 동기화(정부 50,000,000 · 현금 18,000,000)",
              page.input_value("#f-gov") == "50,000,000" and page.input_value("#f-cash") == "18,000,000",
              (page.input_value("#f-gov"), page.input_value("#f-cash")))
        page.click("#sample-cafe")
        page.wait_for_timeout(200)
        check("샘플 ① 동네 카페 복귀(오후의 온도 · gov 20,000,000)",
              "오후의 온도" in page.input_value("#f-name") and page.input_value("#f-gov") == "20,000,000",
              page.input_value("#f-name"))
        check("샘플 ① 활성 표시", "active" in (page.get_attribute("#sample-cafe", "class") or ""))

        # ---- BEP 계산 (탭 2) ----
        print()
        print("BEP 계산 (탭 2)")
        page.click("#tab-2")
        page.wait_for_timeout(250)
        t2 = page.inner_text("#t2-results")
        check("총 사업비 카드 30,000,000원", "30,000,000원" in page.inner_text("#t2-total"), page.inner_text("#t2-total"))
        check("비율 검증 문구(자부담 33.3% · 현금 20.0% · 충족해요)",
              "자부담 비율 33.3%" in page.inner_text("#t2-checks") and "현금 비율 20.0%" in page.inner_text("#t2-checks")
              and "충족해요" in page.inner_text("#t2-checks"), page.inner_text("#t2-checks")[:200])
        check("BEP KPI: 매출 10,400,000원 · 영업이익 +3,240,000원 · BEP 864건 · 회수 2개월",
              "10,400,000원" in page.inner_text("#kpi-rev") and "+3,240,000원" in page.inner_text("#kpi-profit")
              and "864건" in page.inner_text("#kpi-bep") and "2개월" in page.inner_text("#kpi-payback"),
              [page.inner_text("#kpi-rev"), page.inner_text("#kpi-profit"), page.inner_text("#kpi-bep"), page.inner_text("#kpi-payback")])
        # BEP 재계산 동작 확인: 객단가 6,500원 → 변동비 동일 시 계산 불가 경고
        page.fill("#f-var", "6500")
        page.wait_for_timeout(200)
        check("BEP 경계 계산(변동비 = 객단가 → 공헌이익 0원 경고 · '계산 불가')",
              "공헌이익)이 0원" in page.inner_text("#t2-bep-checks") and page.inner_text("#kpi-bep") == "계산 불가",
              (page.inner_text("#kpi-bep"), page.inner_text("#t2-bep-checks")[:120]))
        page.fill("#f-var", "2100")
        page.wait_for_timeout(200)
        check("변동비 원복 후 BEP 864건 재계산", "864건" in page.inner_text("#kpi-bep"), page.inner_text("#kpi-bep"))
        check("가로 넘침 없음(모바일·탭 2)",
              page.evaluate("() => document.documentElement.scrollWidth <= window.innerWidth + 1"),
              page.evaluate("() => [document.documentElement.scrollWidth, window.innerWidth]"))

        # ---- 수익화 링크 · 대가성 문구 ----
        print()
        print("수익화 링크 · 대가성 문구 (모바일)")
        check_links(page, "모바일")
        check("AdSense 확장 자리 주석(HTML 소스) 있음", "[수익화 확장 · Google AdSense]" in page.content())
        disc_vis = page.evaluate(
            "(t) => Array.from(document.querySelectorAll('.disclosure')).filter(e => e.offsetParent !== null && e.innerText.includes(t)).length",
            DISCLOSURE,
        )
        check("대가성 문구가 활성 탭 CTA에 보임", disc_vis >= 1, disc_vis)

        # ---- 모바일 스크린샷: 탭 2 BEP 결과 화면 ----
        page.click("#tab-2")
        page.wait_for_timeout(200)
        page.evaluate("() => window.scrollTo({top: 0, left: 0, behavior: 'instant'})")
        page.wait_for_timeout(200)
        page.screenshot(path=os.path.join(BASE, "live_mobile_v2.png"))
        check("live_mobile_v2.png 저장", os.path.getsize(os.path.join(BASE, "live_mobile_v2.png")) > 10000,
              os.path.join(BASE, "live_mobile_v2.png"))
        scroll_to(page, ".monetize")
        page.screenshot(path=os.path.join(BASE, "live_mobile_promo_v2.png"))
        check("live_mobile_promo_v2.png 저장", os.path.getsize(os.path.join(BASE, "live_mobile_promo_v2.png")) > 10000,
              os.path.join(BASE, "live_mobile_promo_v2.png"))

        check("[모바일] 콘솔 error 0건", len(mstate["console_errors"]) == 0, mstate["console_errors"][:5])
        check("[모바일] pageerror 0건", len(mstate["page_errors"]) == 0, mstate["page_errors"][:5])
        check("[모바일] 콘솔 warning 0건", len(mstate["console_warnings"]) == 0, mstate["console_warnings"][:5])
        check("[모바일] 실패 요청 0건", len(mstate["failed_requests"]) == 0, mstate["failed_requests"][:5])
        check("[모바일] 4xx·5xx 응답 0건", len(mstate["bad_responses"]) == 0, mstate["bad_responses"][:5])
        check("[모바일] 외부(타 도메인) 요청 0건", len(mstate["external_requests"]) == 0, mstate["external_requests"][:5])
        ctx.close()

        # ---------------- 데스크톱 1280×800 ----------------
        print()
        print("=" * 78)
        print("데스크톱 1280×800 (Chromium)")
        print("=" * 78)
        dstate = new_state()
        dctx = browser.new_context(viewport={"width": 1280, "height": 800}, device_scale_factor=1)
        dp = dctx.new_page()
        attach_listeners(dp, dstate)
        dresp = dp.goto(LIVE_URL, wait_until="networkidle")
        dp.evaluate("() => { try { localStorage.clear(); } catch(e){} }")
        dp.reload(wait_until="networkidle")
        check("데스크톱 메인 문서 HTTPS 200 응답",
              bool(dresp) and dresp.status == 200 and dresp.url.startswith("https://"),
              (dresp.status if dresp else None, dresp.url if dresp else None))
        pos = dp.evaluate("""() => {
            const meta = document.querySelector('#psst-meta').getBoundingClientRect();
            const form = document.querySelector('#psst-form').getBoundingClientRect();
            return {metaR: meta.right, formL: form.left, w: window.innerWidth, sw: document.documentElement.scrollWidth};
        }""")
        check("데스크톱 2단 레이아웃(기본정보 왼쪽 · PSST 오른쪽)", pos["formL"] >= pos["metaR"] - 1, pos)
        check("가로 넘침 없음(데스크톱)", pos["sw"] <= pos["w"] + 1, pos)
        for tab in ("1", "2", "3", "4"):
            dp.click("#tab-" + tab)
            dp.wait_for_timeout(200)
            check(f"[데스크톱] 탭 {tab} 열림", dp.is_visible(f"#panel-{tab}") and dp.get_attribute("#tab-" + tab, "aria-selected") == "true")
        dp.click("#tab-2")
        dp.wait_for_timeout(250)
        check("데스크톱 탭 2 결과: 30,000,000원 · 864건 · 2개월",
              "30,000,000원" in dp.inner_text("#t2-results") and "864건" in dp.inner_text("#t2-results")
              and "2개월" in dp.inner_text("#kpi-payback"), dp.inner_text("#t2-results")[:160])
        pos2 = dp.evaluate("""() => {
            const inp = document.querySelector('#panel-2 .inputs').getBoundingClientRect();
            const res = document.querySelector('#t2-results').getBoundingClientRect();
            return {inpR: inp.right, resL: res.left};
        }""")
        check("데스크톱 탭 2 2단 레이아웃(입력 왼쪽 · 결과 오른쪽)", pos2["resL"] >= pos2["inpR"] - 1, pos2)
        check_links(dp, "데스크톱")

        # 데스크톱 스크린샷: 첫 화면(탭 1)
        dp.click("#tab-1")
        dp.wait_for_timeout(200)
        dp.evaluate("() => window.scrollTo({top: 0, left: 0, behavior: 'instant'})")
        dp.wait_for_timeout(200)
        dp.screenshot(path=os.path.join(BASE, "live_desktop_v2.png"))
        check("live_desktop_v2.png 저장", os.path.getsize(os.path.join(BASE, "live_desktop_v2.png")) > 10000,
              os.path.join(BASE, "live_desktop_v2.png"))
        scroll_to(dp, ".monetize")
        dp.screenshot(path=os.path.join(BASE, "live_desktop_promo_v2.png"))
        check("live_desktop_promo_v2.png 저장", os.path.getsize(os.path.join(BASE, "live_desktop_promo_v2.png")) > 10000,
              os.path.join(BASE, "live_desktop_promo_v2.png"))

        check("[데스크톱] 콘솔 error 0건", len(dstate["console_errors"]) == 0, dstate["console_errors"][:5])
        check("[데스크톱] pageerror 0건", len(dstate["page_errors"]) == 0, dstate["page_errors"][:5])
        check("[데스크톱] 콘솔 warning 0건", len(dstate["console_warnings"]) == 0, dstate["console_warnings"][:5])
        check("[데스크톱] 실패 요청 0건", len(dstate["failed_requests"]) == 0, dstate["failed_requests"][:5])
        check("[데스크톱] 4xx·5xx 응답 0건", len(dstate["bad_responses"]) == 0, dstate["bad_responses"][:5])
        check("[데스크톱] 외부(타 도메인) 요청 0건", len(dstate["external_requests"]) == 0, dstate["external_requests"][:5])
        dctx.close()

        browser.close()

    passed = sum(1 for _, ok, _ in results if ok)
    total = len(results)
    print()
    print("=" * 78)
    print(f"라이브 검증 결과: {passed} / {total} 통과")
    if passed != total:
        print("실패 목록:")
        for n, ok, d in results:
            if not ok:
                print("  -", n, "→", str(d)[:300])
        rc = 1
    else:
        print("모든 라이브 검증 통과")
    return rc


if __name__ == "__main__":
    sys.exit(main())
