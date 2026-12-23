/*!
 * 2027 PSST 사업계획서 작성기 — app.js
 * 서버·외부 API 호출 없음. 모든 상태는 이 브라우저(localStorage)에만 저장됩니다.
 */
(function () {
  'use strict';

  var STORAGE_KEY = 'psst_bp_v1';
  var MIN_CHARS = 20; // PSST 항목이 '입력됨'으로 인정되는 최소 글자 수

  /* =========================================================
   * 0. 기본 헬퍼
   * ======================================================= */
  function pad2(n) { return n < 10 ? '0' + n : String(n); }
  function todayStr() {
    var d = new Date();
    return d.getFullYear() + '-' + pad2(d.getMonth() + 1) + '-' + pad2(d.getDate());
  }
  function timeLabel(d) {
    return pad2(d.getHours()) + ':' + pad2(d.getMinutes());
  }
  function fmtNum(n) {
    var x = Math.round(Number(n) || 0);
    return String(x).replace(/\B(?=(\d{3})+(?!\d))/g, ',');
  }
  function fmtWon(n) { return fmtNum(n) + '원'; }
  function fmtSignedWon(n) {
    var x = Math.round(Number(n) || 0);
    return (x < 0 ? '−' : (x > 0 ? '+' : '')) + fmtNum(Math.abs(x)) + '원';
  }
  function pctText(r, digits) {
    var d = (digits === undefined) ? 1 : digits;
    return (Number(r) * 100).toFixed(d) + '%';
  }
  function pctTrim(n) {
    var v = Number(n) || 0;
    return String(Math.round(v * 100) / 100);
  }
  function esc(s) {
    return String(s === null || s === undefined ? '' : s)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  }
  function cloneState(s) { return JSON.parse(JSON.stringify(s)); }
  function ceilToManwon(x) {
    if (!isFinite(x)) return 0;
    return Math.ceil(x / 10000) * 10000;
  }

  /** 금액 문자열 → {value(정수·0원 이상), neg, invalid, empty} */
  function parseNum(str) {
    if (str === null || str === undefined) return { value: 0, neg: false, invalid: false, empty: true };
    var s = String(str).replace(/[,\s₩]/g, '').replace(/−/g, '-');
    if (s === '') return { value: 0, neg: false, invalid: false, empty: true };
    var hasMinus = s.indexOf('-') !== -1;
    var digits = s.replace(/[^0-9.]/g, '');
    if (digits === '' || digits === '.') {
      return { value: 0, neg: hasMinus, invalid: true, empty: false };
    }
    var n = Number(digits);
    if (!isFinite(n)) return { value: 0, neg: hasMinus, invalid: true, empty: false };
    if (hasMinus && n > 0) return { value: 0, neg: true, invalid: false, empty: false };
    return { value: Math.floor(n + 0.5), neg: false, invalid: false, empty: false };
  }

  /** 비율 문자열 → {value(소수), neg, invalid, empty} */
  function parseDec(str) {
    if (str === null || str === undefined) return { value: 0, neg: false, invalid: false, empty: true };
    var s = String(str).replace(/[%,\s]/g, '').replace(/−/g, '-');
    if (s === '') return { value: 0, neg: false, invalid: false, empty: true };
    var hasMinus = s.indexOf('-') !== -1;
    var n = Number(s.replace(/[^0-9.]/g, ''));
    if (!isFinite(n) || s.replace(/[^0-9.]/g, '') === '') {
      return { value: 0, neg: hasMinus, invalid: true, empty: false };
    }
    if (hasMinus && n > 0) return { value: 0, neg: true, invalid: false, empty: false };
    return { value: n, neg: false, invalid: false, empty: false };
  }

  /* =========================================================
   * 1. 지원사업 기준 (2026년 공고 기준 확인 · 예시 기본값)
   *    ※ 연도·지역·사업마다 다르므로 반드시 공고문을 확인해야 한다.
   * ======================================================= */
  var GOALS = {
    pre: {
      id: 'pre',
      label: '예비창업패키지',
      minSelfPct: 0,
      minCashPct: 0,
      refGovMax: null,
      refGovAvg: 40000000,
      baseNote: '2026년 공고 기준: 사업화 자금 평균 4,000만원(1단계 2,000만원 + 중간평가 후 50% 내외 추가) · 총사업비 = 정부지원 100%, 자기부담 없음 · 협약기간 8개월 이내(6월~다음 해 1월). 2027년 공고는 아직 전이며, 사업 개편 보도가 있어 새 공고문 확인이 꼭 필요해요.',
      source: '중소벤처기업부 2026 예비창업패키지 모집 공고(제2026-207호) · 창업진흥원 사업안내 — 2026-12-23 확인'
    },
    early: {
      id: 'early',
      label: '초기창업패키지(일반형)',
      minSelfPct: 30,
      minCashPct: 10,
      refGovMax: 100000000,
      refGovAvg: 50000000,
      baseNote: '2026년 공고 기준: 일반형 최대 1억원(평균 5,000만원) · 자기부담은 본점 소재지에 따라 총사업비의 10%(특별지원)~30%(지방우대 비해당) 이상, 그중 현금 10% 이상 · 기본 예시는 30%예요. 내 지역이 어느 구간인지는 공고 붙임에서 확인하세요.',
      source: '중소벤처기업부 공고 제2026-38호 「2026년도 초기창업패키지(일반형) 모집공고」 · 「중소기업창업 지원사업 통합관리지침」 — 2026-12-23 확인'
    },
    sme: {
      id: 'sme',
      label: '소상공인·지역 지원사업',
      minSelfPct: 30,
      minCashPct: 10,
      refGovMax: 40000000,
      refGovAvg: null,
      baseNote: '예시 기본값: 정부 70% · 자부담 30% 구조(예: 혁신소상공인 창업지원 사업화자금 최대 4,000만원, 소상공인 투자연계 LIPSⅡ 정부지원금 70% 이하 + 자기부담 30% 이상·현금 10% 이상). 사업마다 크게 다르니 공고문의 비율을 직접 확인해 입력하세요.',
      source: '중소벤처기업부 「2026년도 중소벤처기업 지원사업」 · 2026 소상공인 투자연계(LIPS) 공고 — 2026-12-23 확인'
    },
    unknown: {
      id: 'unknown',
      label: '아직 모름 · 직접 정하기',
      minSelfPct: 0,
      minCashPct: 0,
      refGovMax: null,
      refGovAvg: null,
      baseNote: '지원사업을 정했다면 공고문의 자부담 비율을 위 칸에 직접 입력하세요. 0%로 두면 비율 검증(통과/경고) 없이 지금 비율만 보여 드려요.',
      source: ''
    }
  };

  /* =========================================================
   * 2. 업종별 완성 예시 3종
   * ======================================================= */
  var SAMPLES = {
    cafe: {
      label: '동네 카페·소상공인',
      state: {
        name: '오후의 온도 — 저당 수제 디저트 카페',
        oneLiner: '점심 후 졸음을 깨우는 저당 디저트, 4,500원',
        industry: '외식·카페',
        goal: 'sme',
        p1: '점심을 먹고 30분만 지나면 오후 3시쯤 졸음이 몰려오는데, 주변 카페 디저트는 대부분 8,000원이 넘고 당도가 높아요. 2026년 11월 3주 동안 직장인 고객 12명을 인터뷰했더니 9명이 "오후 3시에 당이 땡기지만 가격과 당이 부담된다"고 답했어요.',
        p2: '인터뷰한 12명 중 8명이 "저당 표시가 있고 가격이 비슷하면 바꿀 의향이 있다"고 답해, 가격은 그대로 두고 당만 줄인 디저트가 필요하다고 판단했어요. 전체 커피·간식 시장 규모는 통계청 가계동향조사 등 공식 자료의 최신 연도 수치로 보완할 예정이에요.',
        s1: '협약기간 8개월 안에 ① 저당 시제품 3종(오트밀 쿠키·저당 블루베리 머핀·무가당 바나나 브레드) 완성 → ② 매장 안 테스트 판매 4주 → ③ 주문·재고를 관리하는 간이 포스(POS) 도입 → ④ 배달 채널과 온라인 소개 페이지 등록 순으로 진행해요.',
        s2: '같은 가격대(4,000~5,000원) 대형 카페 디저트는 당이 20~30g 수준이에요(제품 표시 기준 — 비교 제품은 직접 확인 필요). 우리는 설탕 대신 에리스리톨과 바나나 단맛을 써서 당을 30% 줄이고, "오후 3시 한정 세트(디저트 + 아메리카노)"로 재방문을 만드는 점이 달라요. 매일 아침 소량으로 직접 굽는 수제라는 점도 대형 카페가 따라 하기 어려운 강점이에요.',
        s3: '객단가 6,500원(디저트 4,500원 + 아메리카노 2,000원 기준)으로 1잔·1조각 단위로 팔고, 월 1,600건(하루 약 55건)을 목표로 해요. 사무실 단체 주문(10개 이상)은 주 2회 고정 배달로 잡아 매출을 안정적으로 만들어요.',
        s4: '첫 6개월은 매장 방문과 동네 인스타그램·당근 계정으로 테스트한 뒤, 6개월 차부터 사무실 정기 배달과 "저당 디저트 정기권(주 2회)"을 추가해요. 2년 차에는 2호점 또는 냉동 저당 쿠키 낱개 포장으로 온라인 판매를 열고, 남은 재료는 지역 푸드뱅크와 연계해 음식물 쓰레기를 줄일 계획이에요.',
        t1: '대표는 동네 베이커리 4년, 카페 2년 근무 경력으로 레시피 개발과 위생 관리를 직접 해 온 경험이 있어요. 저당·저염 디저트 과정을 수료했고, 주변 사무실·상권 네트워크가 있어 초기 고객을 직접 모을 수 있어요.',
        t2: '처음에는 혼자 영업·제조·포장을 맡고, 3개월 차에 주방 보조 1명을 시간제로 채용해 매출이 늘면 정규직으로 전환할 계획이에요. 원재료는 지역 농산물 직거래처 1곳과 협력해 아몬드 가루·현미가루를 안정적으로 공급받아요.',
        gov: '20,000,000', cash: '6,000,000', inKind: '4,000,000',
        labor: '4,000,000', dev: '3,000,000', marketing: '3,500,000', material: '19,500,000',
        fixed: '3,800,000', varCost: '2,100', price: '6,500', qty: '1,600', extraInit: '0',
        minSelfPct: '30', minCashPct: '10'
      }
    },
    saas: {
      label: 'AI/SaaS 웹서비스',
      state: {
        name: '메모클리어 — 회의 메모를 3줄로 정리하는 AI 웹앱',
        oneLiner: '회의록 쓰는 30분을 3분으로 — 요약 3줄과 할 일, 담당자를 자동으로',
        industry: 'IT·SaaS·앱',
        goal: 'pre',
        p1: '사람이 3~6명인 작은 회의를 자주 하는 팀은 회의가 끝난 뒤 "누가 뭘 하기로 했는지" 정리하는 데 회의만큼 시간을 써요. 2026년 12월 중소기업·스타트업 실무자 10명을 인터뷰했더니 7명이 "회의록 담당이 매번 바뀌고, 빠뜨려서 다시 묻는 일이 있다"고 답했어요.',
        p2: '화상회의와 협업 툴 사용은 늘었지만, 한국어 회의록을 "요약 + 할 일 + 담당자" 형식으로 자동 정리해 주는 가벼운 도구는 드물어요. 인터뷰한 10명 중 8명이 "월 5,000원 이하면 바로 쓸 것"이라고 답해, 유료 전환 가능성이 있다고 판단했어요.',
        s1: '협약기간 8개월을 둘로 나눠요. 1~4개월: ① 회의 음성·텍스트를 받아 요약하는 핵심 기능 첫 시제품(MVP) 출시 → ② 베타 사용자 30팀 확보 → ③ 자료 보호 안내 문서화. 5~8개월: ④ 팀 계정·할 일 관리 연동 → ⑤ 유료 결제(월 5,900원) 붙이기.',
        s2: '대형 해외 서비스는 한국어 회의체 표현(예: "김 대리 그거 목요일까지")을 잘 잡지 못해요. 우리는 요약 3줄 → 결정사항 → 담당·마감 순서의 한국어 회의록 양식을 기본으로 주고, 1인 개발이라 가격을 월 5,900원으로 낮췄어요.',
        s3: '팀 1개당 월 5,900원 정기 구독으로 수익을 내고, 월 500팀(매출 약 495만원)을 목표로 잡아요. 첫 3개월은 무료 베타로 쓰게 한 뒤 유료 전환율 15%를 확인해요.',
        s4: '첫 6개월은 창업지원기관·소상공인 커뮤니티에서 베타 팀을 모으고, 그다음에는 1인 사업자·중소기업 대상 무료 회의록 템플릿 콘텐츠로 유입을 늘려요. 1년 차에 월 매출 500만원, 2년 차에는 기업용 팀 요금제와 협업툴 연동 제휴를 추가해요. 개인정보가 서버에 오래 남지 않도록 저장 기한을 안내해 신뢰를 쌓아요.',
        t1: '대표는 스타트업 백엔드 개발 5년 경력으로 웹 서비스 출시·운영 경험이 있고, 파이썬과 웹 프레임워크를 직접 다룰 수 있어요. 사내 회의록 자동화 도구를 만들어 20명이 6개월간 쓴 경험도 있어요.',
        t2: '초기에는 대표 혼자 개발하고, 3개월 차부터 베타 사용자 의견을 정리할 기획·고객문의 파트너 1명을 프리랜서로 외주해요. 보안 자문은 정보보호 경력이 있는 기존 동료에게 자문 형태로 협력해요.',
        gov: '40,000,000', cash: '0', inKind: '0',
        labor: '12,000,000', dev: '18,000,000', marketing: '6,000,000', material: '4,000,000',
        fixed: '2,400,000', varCost: '800', price: '9,900', qty: '500', extraInit: '1,000,000',
        minSelfPct: '0', minCashPct: '0'
      }
    },
    commerce: {
      label: '이커머스·브랜드',
      state: {
        name: '멍테이블 — 반려견 수제 간식 정기구독',
        oneLiner: '매달 새 간식 3종을 문 앞까지 — 알레르기 확인 후 맞춤 박스로',
        industry: '소매·이커머스',
        goal: 'early',
        p1: '반려견 보호자는 "어떤 간식이 우리 아이에게 안전한지" 알기 어려워요. 2026년 10월 보호자 20명 설문에서 14명이 "새 간식을 살 때마다 원재료를 하나하나 검색해야 한다"고 답했어요. 성분 표시가 작고 알레르기 정보를 찾기 어렵다는 의견이 많았어요.',
        p2: '설문한 20명 중 11명이 "월 2만원대 맞춤 박스라면 쓸 의향이 있다"고 답했어요. 반려동물 양육 가구 수는 농림축산식품부 동물보호 인식조사 등 공식 자료의 최신 연도 수치로 확인해 보완할 예정이에요. 알레르기 맞춤 정기구독 간식은 선택지가 거의 없다고 판단했어요.',
        s1: '협약기간 8개월 동안 ① 반려견 알레르기 5문항 체크 페이지 제작 → ② 수제 간식 6종 레시피 정리와 포장 준비 → ③ 첫 박스 300개 판매 → ④ 배송·재주문 자동화 순으로 진행해요. 오픈 2개월 차부터 첫 구독자 150명을 목표로 해요.',
        s2: '기존 정기배송 간식은 한 종류를 반복 배송해 질리기 쉬워요. 우리는 매달 다른 간식 3종에 알레르기 유발 재료 제외 체크리스트를 함께 넣고, 문의하면 사람이 직접 답해요. 소량 수제라 첨가물을 최소화한 점도 달라요.',
        s3: '1박스 16,900원(월 1회 정기배송)으로 판매해 월 600건(매출 약 1,014만원)을 목표로 해요. 첫 배송 후 재구매율 40%를 유지해 매달 반복되는 구독 매출을 쌓는 구조예요.',
        s4: '첫 6개월은 인스타그램·네이버 블로그 후기와 반려견 커뮤니티 체험단으로 첫 구독자를 모으고, 6개월 차부터 "나이별 추천 박스"와 유통 채널 입점을 추진해요. 2년 차에는 알레르기 데이터를 쌓아 추천을 정교하게 만들고, 포장재를 종이로 바꿔 플라스틱을 줄일 계획이에요.',
        t1: '대표는 반려견 간식 제조 경력 2년(반려동물 관련 교육 수료)과 온라인 스토어 운영 1년 경험이 있어요. 제조와 포장은 직접 하고, 마케팅은 외부에 맡긴 경험이 있어요.',
        t2: '지금은 대표와 제조·포장 담당 1명이 함께 일하고, 3개월 차부터 재고·배송 담당 1명을 채용할 계획이에요. 포장재 업체 1곳과 협력하고, 수의사 1명에게 알레르기 정보 검수를 자문으로 받아요.',
        gov: '50,000,000', cash: '18,000,000', inKind: '7,000,000',
        labor: '9,000,000', dev: '14,000,000', marketing: '22,000,000', material: '30,000,000',
        fixed: '4,500,000', varCost: '4,800', price: '16,900', qty: '600', extraInit: '0',
        minSelfPct: '30', minCashPct: '10'
      }
    }
  };

  var TEXT_FIELDS = [
    ['f-name', 'name'], ['f-oneliner', 'oneLiner'],
    ['f-p1', 'p1'], ['f-p2', 'p2'],
    ['f-s1', 's1'], ['f-s2', 's2'], ['f-s3', 's3'], ['f-s4', 's4'],
    ['f-t1', 't1'], ['f-t2', 't2']
  ];
  var SELECT_FIELDS = [['f-industry', 'industry'], ['f-goal', 'goal'], ['f-goal-2', 'goal']];
  var AMOUNT_FIELDS = [
    ['f-gov', 'gov'], ['f-cash', 'cash'], ['f-inkind', 'inKind'],
    ['f-labor', 'labor'], ['f-dev', 'dev'], ['f-marketing', 'marketing'], ['f-material', 'material'],
    ['f-fixed', 'fixed'], ['f-var', 'varCost'], ['f-price', 'price'], ['f-qty', 'qty'], ['f-extra', 'extraInit'],
    ['f-minself', 'minSelfPct'], ['f-mincash', 'minCashPct']
  ];

  var state = null;
  var currentTab = 1;
  var promptCache = {};
  var toastTimer = null;

  /* =========================================================
   * 3. 계산 엔진 (verify_calc.py 와 같은 식 · 같은 경계 처리)
   * ======================================================= */
  function collectCalc(s) {
    var amountKeys = ['gov', 'cash', 'inKind', 'labor', 'dev', 'marketing', 'material', 'fixed', 'varCost', 'price', 'qty', 'extraInit'];
    var labels = {
      gov: '정부지원금', cash: '자부담 현금', inKind: '자부담 현물', labor: '인건비', dev: '개발·외주',
      marketing: '마케팅', material: '재료비', fixed: '월 고정비', varCost: '건당 변동비', price: '객단가',
      qty: '판매량', extraInit: '기타 초기비용'
    };
    var out = { negNames: [], negSet: {}, invalidNames: [] };
    amountKeys.forEach(function (k) {
      var p = parseNum(s[k]);
      out[k] = p.value;
      if (p.neg) { out.negNames.push(labels[k]); out.negSet[k] = true; }
      if (p.invalid) out.invalidNames.push(labels[k]);
    });
    var ms = parseDec(s.minSelfPct), mc = parseDec(s.minCashPct);
    out.minSelfPct = ms.value;
    out.minCashPct = mc.value;
    if (ms.neg || mc.neg) out.negNames.push('최소 비율');
    out.allZero = amountKeys.every(function (k) { return out[k] === 0; });
    return out;
  }

  function calcBudget(i) {
    var gov = Math.max(0, Number(i.gov) || 0);
    var cash = Math.max(0, Number(i.cash) || 0);
    var inKind = Math.max(0, Number(i.inKind) || 0);
    var labor = Math.max(0, Number(i.labor) || 0);
    var dev = Math.max(0, Number(i.dev) || 0);
    var marketing = Math.max(0, Number(i.marketing) || 0);
    var material = Math.max(0, Number(i.material) || 0);

    var total = gov + cash + inKind;
    var self = cash + inKind;
    var itemsSum = labor + dev + marketing + material;
    var gap = total - itemsSum;

    function safeDiv(a, b) { return b > 0 ? a / b : 0; }
    var govRatio = safeDiv(gov, total);
    var cashRatio = safeDiv(cash, total);
    var inKindRatio = safeDiv(inKind, total);
    var selfRatio = safeDiv(self, total);
    var itemsRatio = safeDiv(itemsSum, total);

    var minSelfRaw = Math.max(0, Number(i.minSelfPct) || 0) / 100;
    var minCashRaw = Math.max(0, Number(i.minCashPct) || 0) / 100;
    var minSelf = Math.min(1, minSelfRaw);
    var minCash = Math.min(1, minCashRaw);

    var eps = 1e-9;
    var selfShort = total > 0 && minSelf > 0 && (selfRatio + eps < minSelf);
    var cashShort = total > 0 && minCash > 0 && (cashRatio + eps < minCash);

    // 정부지원금 기준 최소 총사업비(만원 단위 올림) — 공고 예시와 같은 방식
    var minTotal = (gov > 0 && minSelf > 0 && minSelf < 1) ? ceilToManwon(gov / (1 - minSelf)) : null;
    var minSelfAmount = (minTotal !== null) ? (minTotal - gov) : null;
    var minCashAmount = (minTotal !== null) ? (minCash > 0 ? ceilToManwon(minTotal * minCash) : 0) : null;

    var selfDeficit = (selfShort && minSelfAmount !== null) ? Math.max(0, minSelfAmount - self) : 0;
    var cashDeficit = (cashShort && minCashAmount !== null) ? Math.max(0, minCashAmount - cash) : 0;

    return {
      gov: gov, cash: cash, inKind: inKind,
      labor: labor, dev: dev, marketing: marketing, material: material,
      total: total, self: self, itemsSum: itemsSum, gap: gap,
      govRatio: govRatio, cashRatio: cashRatio, inKindRatio: inKindRatio,
      selfRatio: selfRatio, itemsRatio: itemsRatio,
      minSelf: minSelf, minCash: minCash,
      minSelfRaw: minSelfRaw, minCashRaw: minCashRaw,
      selfShort: selfShort, cashShort: cashShort,
      minTotal: minTotal, minSelfAmount: minSelfAmount, minCashAmount: minCashAmount,
      selfDeficit: selfDeficit, cashDeficit: cashDeficit,
      mismatch: itemsSum !== total,
      over: itemsSum > total,
      ratioInvalid: minSelfRaw > 1 || minCashRaw > 1
    };
  }

  function calcBep(i) {
    var fixed = Math.max(0, Number(i.fixed) || 0);
    var price = Math.max(0, Number(i.price) || 0);
    var varCost = Math.max(0, Number(i.varCost) || 0);
    var qty = Math.max(0, Number(i.qty) || 0);
    var cash = Math.max(0, Number(i.cash) || 0);
    var extraInit = Math.max(0, Number(i.extraInit) || 0);

    var monthlyRevenue = price * qty;
    var monthlyVar = varCost * qty;
    var unitContribution = price - varCost;
    var monthlyContribution = unitContribution * qty;
    var monthlyProfit = monthlyRevenue - monthlyVar - fixed;
    var monthlyTotalCost = monthlyVar + fixed;
    var contributionRate = price > 0 ? unitContribution / price : 0;

    var bepQty = null;
    var bepRevenue = null;
    var status = 'ok';
    if (price <= 0) {
      status = 'no_price';
    } else if (unitContribution <= 0) {
      status = 'no_contribution'; // 변동비 >= 객단가 → 손익분기점 없음(적자 구조)
    } else {
      bepQty = fixed === 0 ? 0 : Math.ceil(fixed / unitContribution);
      bepRevenue = Math.round(fixed * price / unitContribution);
    }

    var initInvest = cash + extraInit;
    var paybackMonths = null;
    var paybackStatus = 'ok';
    if (initInvest <= 0) {
      paybackMonths = 0;
      paybackStatus = 'no_invest';
    } else if (monthlyProfit <= 0) {
      paybackStatus = 'no_profit';
    } else {
      paybackMonths = Math.ceil(initInvest / monthlyProfit);
    }

    return {
      fixed: fixed, price: price, varCost: varCost, qty: qty,
      monthlyRevenue: monthlyRevenue, monthlyVar: monthlyVar, monthlyTotalCost: monthlyTotalCost,
      unitContribution: unitContribution, monthlyContribution: monthlyContribution,
      monthlyProfit: monthlyProfit, contributionRate: contributionRate,
      bepQty: bepQty, bepRevenue: bepRevenue, status: status,
      initInvest: initInvest, paybackMonths: paybackMonths, paybackStatus: paybackStatus,
      qtyVsBep: (bepQty !== null ? qty >= bepQty : null)
    };
  }

  /* ---------- 검증 문구 ---------- */
  function budgetChecks(b, inp, goal) {
    var out = [];
    if (b.total === 0) out.push({ kind: 'info', icon: 'ℹ', text: '총 사업비가 0원이에요. 정부지원금·자부담 현금·현물을 입력하면 비율을 자동으로 검증해 드려요.' });
    if (b.ratioInvalid) out.push({ kind: 'warn', icon: '!', text: '최소 비율은 100% 이하로 입력해 주세요. (지금은 100%로 보고 계산했어요)' });
    if (inp.minSelfPct > 0 && inp.minCashPct > inp.minSelfPct) out.push({ kind: 'warn', icon: '!', text: '현금 최소 비율은 자부담 비율보다 클 수 없어요. 숫자를 다시 확인해 주세요.' });
    if (b.selfShort) {
      var extra = '';
      if (b.minSelfAmount !== null) extra = ' 정부지원금 ' + fmtWon(b.gov) + ' 기준 최소 자부담은 ' + fmtWon(b.minSelfAmount) + '이고, ' + fmtWon(b.selfDeficit) + ' 더 있어야 해요.';
      out.push({ kind: 'bad', icon: '✕', text: '자부담이 부족해요 — 지금 자부담 비율 ' + pctText(b.selfRatio) + ' (예시 기준 ' + pctTrim(inp.minSelfPct) + '% 이상).' + extra });
    } else if (b.total > 0 && b.minSelfRaw > 0 && b.minSelfRaw <= 1) {
      out.push({ kind: 'ok', icon: '✓', text: '자부담 비율 ' + pctText(b.selfRatio) + ' — 예시 기준(' + pctTrim(inp.minSelfPct) + '% 이상)을 충족해요.' });
    }
    if (b.cashShort) {
      var extraC = (b.minCashAmount !== null) ? ' 최소 현금 ' + fmtWon(b.minCashAmount) + '이 필요해요(부족 ' + fmtWon(b.cashDeficit) + ').' : '';
      out.push({ kind: 'bad', icon: '✕', text: '현금 자부담이 부족해요 — 지금 현금 비율 ' + pctText(b.cashRatio) + ' (예시 기준 ' + pctTrim(inp.minCashPct) + '% 이상).' + extraC });
    } else if (b.total > 0 && b.minCashRaw > 0 && b.minCashRaw <= 1) {
      out.push({ kind: 'ok', icon: '✓', text: '현금 비율 ' + pctText(b.cashRatio) + ' — 예시 기준(' + pctTrim(inp.minCashPct) + '% 이상)을 충족해요.' });
    }
    if (b.total > 0 && b.minSelfRaw === 0 && b.minCashRaw === 0) {
      if (goal && goal.id === 'pre') {
        out.push({ kind: 'info', icon: 'ℹ', text: '예비창업패키지는 2026년 공고 기준 자기부담사업비가 없어요(정부지원 100%). 자부담이 있으면 비율만 보여 드려요.' });
      } else {
        out.push({ kind: 'info', icon: 'ℹ', text: '자부담 기준이 0%로 되어 있어 통과/경고 없이 지금 비율만 보여 드려요. 공고문 기준이 있으면 비율 칸에 직접 입력하세요.' });
      }
    }
    if (goal && goal.refGovMax && b.gov > goal.refGovMax) {
      out.push({ kind: 'info', icon: 'ℹ', text: '정부지원금이 예시 기준 최대치(' + fmtWon(goal.refGovMax) + ')를 넘어요 — 해당 공고문을 확인하세요.' });
    }
    if (inp.negNames && inp.negNames.length) {
      out.push({ kind: 'warn', icon: '!', text: '음수로 입력한 값(' + inp.negNames.join(', ') + ')은 0원으로 계산했어요. 0원 이상으로 다시 입력해 주세요.' });
    }
    if (inp.invalidNames && inp.invalidNames.length) {
      out.push({ kind: 'warn', icon: '!', text: '숫자로 읽을 수 없는 값(' + inp.invalidNames.join(', ') + ')은 0원으로 계산했어요.' });
    }
    return out;
  }

  function bepChecks(k, inp) {
    var out = [];
    var anyInput = inp.price > 0 || inp.varCost > 0 || inp.fixed > 0 || inp.qty > 0 || inp.extraInit > 0;
    if (!anyInput) {
      out.push({ kind: 'info', icon: 'ℹ', text: '객단가·변동비·고정비·판매량을 입력하면 월 매출, 영업이익, 손익분기점(BEP), 자금 회수 기간을 자동으로 계산해 드려요.' });
    } else if (inp.price <= 0) {
      out.push({ kind: 'bad', icon: '✕', text: '객단가가 0원이라 손익분기점(BEP)을 계산할 수 없어요. 한 건당 판매 가격(객단가)을 입력해 주세요.' });
    } else if (k.unitContribution < 0) {
      out.push({ kind: 'bad', icon: '✕', text: '적자 구조예요 — 한 건 팔 때마다 ' + fmtWon(-k.unitContribution) + '씩 손해가 나요(건당 변동비 ' + fmtWon(inp.varCost) + ' > 객단가 ' + fmtWon(inp.price) + '). 아무리 팔아도 손익분기점이 없어요.' });
    } else if (k.unitContribution === 0) {
      out.push({ kind: 'bad', icon: '✕', text: '한 건을 팔 때 남는 돈(공헌이익)이 0원이에요(객단가 = 건당 변동비 ' + fmtWon(inp.price) + '). 아무리 팔아도 고정비를 못 벌어요 — 객단가를 올리거나 변동비를 줄여 주세요.' });
    } else if (k.bepQty === 0) {
      out.push({ kind: 'ok', icon: '✓', text: '월 고정비가 0원이면 손익분기점(BEP) 판매량은 0건이에요.' });
    }

    if (anyInput && inp.price > 0 && k.unitContribution > 0 && k.bepQty !== null) {
      if (inp.qty === 0) {
        out.push({ kind: 'info', icon: 'ℹ', text: '판매량이 0건이면 매출 0원, 월 영업이익은 −' + fmtWon(k.fixed) + '이에요. 판매량을 입력하면 BEP와 비교해 드려요.' });
      } else if (k.monthlyProfit < 0) {
        out.push({ kind: 'warn', icon: '!', text: '지금 가정(월 ' + fmtNum(inp.qty) + '건)으로는 매달 ' + fmtWon(-k.monthlyProfit) + ' 적자예요. BEP까지 ' + fmtNum(Math.max(0, k.bepQty - inp.qty)) + '건 더 팔아야 본전이에요.' });
      } else if (k.monthlyProfit > 0) {
        out.push({ kind: 'ok', icon: '✓', text: '지금 가정(월 ' + fmtNum(inp.qty) + '건)은 BEP(' + fmtNum(k.bepQty) + '건)보다 ' + fmtNum(inp.qty - k.bepQty) + '건 많아 매달 ' + fmtWon(k.monthlyProfit) + ' 이익이에요.' });
      } else {
        out.push({ kind: 'ok', icon: '✓', text: '지금 가정(월 ' + fmtNum(inp.qty) + '건)은 딱 BEP(본전)예요. 한 건 더 팔면 이익이 나요.' });
      }
    }

    if (k.paybackStatus === 'no_invest') {
      out.push({ kind: 'info', icon: 'ℹ', text: '회수할 초기 투자금(자부담 현금 + 기타 초기비용)이 0원이에요.' });
    } else if (k.paybackStatus === 'no_profit') {
      out.push({ kind: 'warn', icon: '!', text: '월 영업이익이 ' + fmtSignedWon(k.monthlyProfit) + '이라 투자금 ' + fmtWon(k.initInvest) + '을 회수할 수 없어요(회수 불가). 이익이 나야 회수 개월을 계산할 수 있어요.' });
    } else if (k.paybackStatus === 'ok') {
      out.push({ kind: 'ok', icon: '✓', text: '초기 투자금 ' + fmtWon(k.initInvest) + ' ÷ 월 영업이익 ' + fmtWon(k.monthlyProfit) + ' → 약 ' + k.paybackMonths + '개월이면 회수해요(올림 계산).' });
    }

    var bepNeg = ['price', 'varCost', 'fixed', 'qty', 'extraInit'].filter(function (key) { return inp.negSet && inp.negSet[key]; });
    if (bepNeg.length) {
      out.push({ kind: 'warn', icon: '!', text: '음수로 입력한 값은 0원으로 바꿔 계산했어요. 0원 이상으로 다시 입력해 주세요.' });
    }
    return out;
  }

  function renderChecks(list) {
    return list.map(function (c) {
      return '<li class="check-item ' + c.kind + '"><span class="ci-ico" aria-hidden="true">' + c.icon + '</span><span>' + c.text + '</span></li>';
    }).join('');
  }

  function paybackText(k) {
    if (k.paybackStatus === 'no_invest') return '회수할 돈 없음';
    if (k.paybackStatus === 'no_profit') return '회수 불가';
    return k.paybackMonths + '개월';
  }
  function bepQtyText(k) {
    return k.bepQty === null ? '계산 불가' : fmtNum(k.bepQty) + '건';
  }

  /* =========================================================
   * 4. 탭 2 렌더링
   * ======================================================= */
  function renderFinance() {
    var el = document.getElementById('t2-results');
    if (!el) return;
    var inp = collectCalc(state);
    var b = calcBudget(inp);
    var k = calcBep(inp);
    var goal = GOALS[state.goal] || GOALS.unknown;

    /* ① 총 사업비 카드 */
    var checkHtml = renderChecks(budgetChecks(b, inp, goal));
    var sumHtml =
      '<div class="card sum-card">' +
        '<div class="sum-head"><span class="sum-label">총 사업비 (정부 + 내 돈)</span><span class="sum-goal">목표: ' + esc(goal.label) + '</span></div>' +
        '<p class="sum-value" id="t2-total">' + fmtWon(b.total) + '</p>' +
        '<div class="stack" role="img" aria-label="자금 구성 비율 막대: 정부지원금 ' + pctText(b.govRatio) + ', 자부담 현금 ' + pctText(b.cashRatio) + ', 자부담 현물 ' + pctText(b.inKindRatio) + '">' +
          '<span class="stack-gov" style="width:' + (b.govRatio * 100).toFixed(2) + '%"></span>' +
          '<span class="stack-cash" style="width:' + (b.cashRatio * 100).toFixed(2) + '%"></span>' +
          '<span class="stack-inkind" style="width:' + (b.inKindRatio * 100).toFixed(2) + '%"></span>' +
        '</div>' +
        '<ul class="legend">' +
          '<li><i class="dot gov" aria-hidden="true"></i>정부지원금 <b>' + fmtWon(b.gov) + '</b><span class="ratio">' + pctText(b.govRatio) + '</span></li>' +
          '<li><i class="dot cash" aria-hidden="true"></i>자부담 현금 <b>' + fmtWon(b.cash) + '</b><span class="ratio">' + pctText(b.cashRatio) + '</span></li>' +
          '<li><i class="dot inkind" aria-hidden="true"></i>자부담 현물 <b>' + fmtWon(b.inKind) + '</b><span class="ratio">' + pctText(b.inKindRatio) + '</span></li>' +
        '</ul>' +
        '<ul class="checks" id="t2-checks">' + checkHtml + '</ul>' +
      '</div>';

    /* ② 세부 집행 계획 카드 */
    var itemDefs = [
      ['i1', '인건비', '직원 급여', b.labor],
      ['i2', '개발·외주', '제작·용역', b.dev],
      ['i3', '마케팅', '광고·홍보', b.marketing],
      ['i4', '재료비', '원재료·부자재', b.material]
    ];
    var itemBars = itemDefs.map(function (d) {
      var w = b.total > 0 ? Math.min(100, d[3] / b.total * 100) : 0;
      return '<div class="ibar-row ' + d[0] + '">' +
        '<span class="ibar-name">' + d[1] + ' <small>' + d[2] + '</small></span>' +
        '<span class="ibar-val">' + fmtWon(d[3]) + ' · ' + pctText(b.total > 0 ? d[3] / b.total : 0) + '</span>' +
        '<div class="ibar-track"><i style="width:' + w.toFixed(2) + '%"></i></div>' +
      '</div>';
    }).join('');

    var matchHtml;
    if (b.mismatch) {
      var diffTxt = b.gap > 0
        ? '세부 집행 합계가 총 사업비보다 ' + fmtWon(b.gap) + ' 적어요(아직 덜 배분).'
        : '세부 집행 합계가 총 사업비보다 ' + fmtWon(-b.gap) + ' 많아요(초과 배분).';
      matchHtml = '<div class="err-box" id="t2-mismatch">⚠️ 합계 불일치 — 총 사업비 ' + fmtWon(b.total) + ' vs 세부 집행 합계 ' + fmtWon(b.itemsSum) + ' · 차이 ' + fmtWon(Math.abs(b.gap)) + ' · ' + diffTxt + '</div>';
    } else {
      matchHtml = '<div class="ok-box" id="t2-match">✓ 세부 집행 합계가 총 사업비와 같아요(' + fmtWon(b.itemsSum) + ').</div>';
    }
    var execHtml =
      '<div class="card">' +
        '<h3 class="sub-title">세부 집행 계획 — 어디에 얼마나 쓸까요?</h3>' +
        '<div class="item-bars">' + itemBars + '</div>' +
        '<div class="items-sum' + (b.mismatch ? ' bad' : '') + '"><span>세부 집행 합계</span><b id="t2-items-sum">' + fmtWon(b.itemsSum) + '</b><span class="muted">총 사업비의 ' + pctText(b.itemsRatio) + '</span></div>' +
        matchHtml +
      '</div>';

    /* ③ 한 달 손익 · BEP 카드 */
    var profitCls = k.monthlyProfit > 0 ? 'pos' : (k.monthlyProfit < 0 ? 'neg' : '');
    var maxQ = Math.max(inp.qty, k.bepQty || 0, 1);
    var wQ = Math.min(100, inp.qty / maxQ * 100);
    var wBep = k.bepQty === null ? 0 : Math.min(100, k.bepQty / maxQ * 100);
    var maxMoney = Math.max(k.monthlyRevenue, k.monthlyTotalCost, Math.abs(k.monthlyProfit), 1);
    var wRev = Math.min(100, k.monthlyRevenue / maxMoney * 100);
    var wCost = Math.min(100, k.monthlyTotalCost / maxMoney * 100);
    var wProfit = Math.min(100, Math.abs(k.monthlyProfit) / maxMoney * 100);
    var profitBarCls = k.monthlyProfit < 0 ? 'neg' : 'rev';
    var bepSub = k.bepQty === null
      ? '아래 안내를 확인하세요'
      : (k.bepQty === 0 ? '월 고정비 0원 → 0건' : '월 고정비 ÷ 건당 공헌이익 ' + fmtWon(k.unitContribution));

    var vizHtml =
      '<div class="viz" aria-label="가정 판매량과 손익분기점 비교 막대">' +
        '<p class="viz-title">① 내 가정 판매량 vs 손익분기점(BEP) 판매량</p>' +
        '<div class="viz-row">' +
          '<span class="viz-name">내 가정 판매량</span><span class="viz-val">' + fmtNum(inp.qty) + '건</span>' +
          '<div class="viz-track"><i class="viz-bar qty" style="width:' + wQ.toFixed(2) + '%"></i></div>' +
        '</div>' +
        '<div class="viz-row">' +
          '<span class="viz-name">BEP(본전) 판매량</span><span class="viz-val">' + bepQtyText(k) + '</span>' +
          '<div class="viz-track"><i class="viz-bar bep" style="width:' + wBep.toFixed(2) + '%"></i></div>' +
        '</div>' +
        '<p class="viz-title">② 월 매출 vs 월 총비용(고정비 + 변동비) vs 월 영업이익</p>' +
        '<div class="viz-row">' +
          '<span class="viz-name">월 매출</span><span class="viz-val">' + fmtWon(k.monthlyRevenue) + '</span>' +
          '<div class="viz-track"><i class="viz-bar rev" style="width:' + wRev.toFixed(2) + '%"></i></div>' +
        '</div>' +
        '<div class="viz-row">' +
          '<span class="viz-name">월 총비용</span><span class="viz-val">' + fmtWon(k.monthlyTotalCost) + '</span>' +
          '<div class="viz-track"><i class="viz-bar cost" style="width:' + wCost.toFixed(2) + '%"></i></div>' +
        '</div>' +
        '<div class="viz-row">' +
          '<span class="viz-name">월 영업이익</span><span class="viz-val">' + fmtSignedWon(k.monthlyProfit) + '</span>' +
          '<div class="viz-track"><i class="viz-bar ' + profitBarCls + '" style="width:' + wProfit.toFixed(2) + '%"></i></div>' +
        '</div>' +
        (k.bepRevenue !== null ? '<p class="hint">BEP 매출(이론값): 약 ' + fmtWon(k.bepRevenue) + ' · 건당 공헌이익 ' + fmtWon(k.unitContribution) + ' (' + pctText(k.contributionRate) + ')</p>' : '') +
      '</div>';

    var bepHtml =
      '<div class="card" id="bep-card">' +
        '<h3 class="sub-title">한 달 손익 · 손익분기점(BEP) · 자금 회수</h3>' +
        '<div class="kpi-grid">' +
          '<div class="kpi"><span>월 매출</span><b id="kpi-rev">' + fmtWon(k.monthlyRevenue) + '</b><small>객단가 × 예상 판매량</small></div>' +
          '<div class="kpi ' + profitCls + '"><span>월 영업이익</span><b id="kpi-profit">' + fmtSignedWon(k.monthlyProfit) + '</b><small>월 매출 − 변동비 − 고정비</small></div>' +
          '<div class="kpi"><span>BEP 판매량 (월)</span><b id="kpi-bep">' + bepQtyText(k) + '</b><small>' + bepSub + '</small></div>' +
          '<div class="kpi"><span>자금 회수 기간</span><b id="kpi-payback">' + paybackText(k) + '</b><small>회수 대상 ' + fmtWon(k.initInvest) + '</small></div>' +
        '</div>' +
        vizHtml +
        '<ul class="checks" id="t2-bep-checks">' + renderChecks(bepChecks(k, inp)) + '</ul>' +
      '</div>';

    /* ④ 지원사업 기준 참고 */
    var basisMini =
      '<div class="card basis-mini">' +
        '<h3 class="sub-title">지원사업 기준 참고 <span class="badge est">예시 기본값 · 공고문 확인 필수</span></h3>' +
        '<p>' + esc(goal.baseNote) + '</p>' +
        (goal.source ? '<p class="hint">' + esc(goal.source) + '</p>' : '') +
        '<p class="hint">기준 비율은 ① 그룹의 ‘최소 자부담 비율 / 현금 최소 비율’ 칸에서 직접 고칠 수 있어요.</p>' +
      '</div>';

    el.innerHTML = sumHtml + execHtml + bepHtml + basisMini;
  }

  /* =========================================================
   * 5. 맞춤 AI 프롬프트
   * ======================================================= */
  var ROLE = '당신은 중소벤처기업부 창업지원사업(예비창업패키지·초기창업패키지·소상공인 지원사업)의 서류평가와 발표평가를 여러 차례 해 온 심사위원이자 사업계획서 코치입니다.';
  var SAFETY = '내 초안에 없는 통계·인터뷰 수치·출처·경쟁사명을 지어내지 말고, 필요한 자리는 [확인 필요: 무엇을 확인할지]로 표시하세요. 과장 표현과 "합격 보장", "100% 성공" 같은 표현은 쓰지 마세요.';

  function promptContext(s, inp, b, k) {
    var goal = GOALS[s.goal] || GOALS.unknown;
    function orDash(v) { return (v && String(v).trim()) ? String(v).trim() : '(아직 입력 안 함)'; }
    var gapTxt = b.mismatch
      ? '총 사업비와 ' + fmtWon(Math.abs(b.gap)) + (b.gap > 0 ? ' 차이(덜 배분)' : ' 초과 배분')
      : '총 사업비와 일치';
    var bepTxt = k.bepQty === null ? '계산 불가(변동비가 객단가 이상)' : fmtNum(k.bepQty) + '건';
    var payTxt = k.paybackStatus === 'ok' ? k.paybackMonths + '개월' : (k.paybackStatus === 'no_invest' ? '회수 대상 없음' : '회수 불가(적자)');
    return [
      '- 사업명: ' + orDash(s.name),
      '- 한 줄 소개: ' + orDash(s.oneLiner),
      '- 업종: ' + orDash(s.industry),
      '- 목표 지원사업: ' + goal.label,
      '- 총 사업비: ' + fmtWon(b.total) + ' (정부지원금 ' + fmtWon(b.gov) + ' · 자부담 현금 ' + fmtWon(b.cash) + ' · 자부담 현물 ' + fmtWon(b.inKind) + ' · 자부담 비율 ' + pctText(b.selfRatio) + ')',
      '- 세부 집행: 인건비 ' + fmtWon(inp.labor) + ' / 개발·외주 ' + fmtWon(inp.dev) + ' / 마케팅 ' + fmtWon(inp.marketing) + ' / 재료비 ' + fmtWon(inp.material) + ' (합계 ' + fmtWon(b.itemsSum) + ', ' + gapTxt + ')',
      '- 한 달 손익: 객단가 ' + fmtWon(inp.price) + ' · 건당 변동비 ' + fmtWon(inp.varCost) + ' · 월 고정비 ' + fmtWon(inp.fixed) + ' · 예상 판매량 ' + fmtNum(inp.qty) + '건',
      '- 계산 결과: 월 매출 ' + fmtWon(k.monthlyRevenue) + ' · 월 영업이익 ' + fmtSignedWon(k.monthlyProfit) + ' · BEP 판매량 ' + bepTxt + ' · 자금 회수 ' + payTxt
    ].join('\n');
  }

  function orEmpty(v) { return (v && String(v).trim()) ? String(v).trim() : '(아직 입력 안 함)'; }

  function buildPrompts(s, inp, b, k) {
    var ctx = promptContext(s, inp, b, k);
    var out = [];

    out.push({
      id: 'p', tag: 'P', title: '문제인식(P) 고도화',
      desc: '시장 현황·문제점·필요성 문단을 심사위원 관점에서 다듬어요.',
      text: ROLE + '\n\n아래 [내 사업]의 사업계획서 ‘1. 문제 인식(Problem)’ 초안을 공식 양식 기준으로 고도화해 주세요.\n\n' +
        '[내 사업]\n' + ctx + '\n\n' +
        '[현재 초안 — 1. 문제 인식(Problem)]\n' +
        '- Q1. 누가, 어떤 상황에서 얼마나 불편한가요?: ' + orEmpty(s.p1) + '\n' +
        '- Q2. 왜 지금 이 아이템이 필요한가요?: ' + orEmpty(s.p2) + '\n\n' +
        '[심사위원이 보는 포인트]\n' +
        '- 국내외 시장 현황과 문제점이 ‘누가·어디서·얼마나’ 구체적으로 적혀 있는가\n' +
        '- 문제 해결을 위한 아이템의 필요성과 개발 동기가 자연스럽게 이어지는가\n' +
        '- 주장마다 확인 가능한 근거(통계 출처·기준 연도, 인터뷰 대상·시기)가 붙어 있는가\n\n' +
        '[요청]\n' +
        '1. 초안에서 약한 부분 3가지를 짚고, 왜 약한지 한 줄씩 설명해 주세요.\n' +
        '2. 빠진 근거가 있으면 ‘무엇을 어떤 기준으로 확인하면 되는지’를 목록으로 알려 주세요.\n' +
        '3. 공식 양식 항목(국내외 시장 현황 및 문제점 → 아이템의 필요성) 순서에 맞춰 600~900자 분량의 개선 문단을 써 주세요. 내가 쓴 사실관계는 바꾸지 말고 문장만 다듬어 주세요.\n' +
        '4. 마지막에 발표 때 나올 만한 질문 2개와 답변 방향을 한 줄씩 적어 주세요.\n\n' +
        '[주의] ' + SAFETY + '\n\n' +
        '[출력 형식] markdown 소제목 ① 약점 ② 확인 필요 ③ 개선 문단 ④ 예상 질문'
    });

    out.push({
      id: 's1', tag: 'S', title: '실현가능성(S) · 개발 계획',
      desc: '협약기간 안에 만들 계획과 일정을 구체적인 표로 정리해요.',
      text: ROLE + '\n\n아래 [내 사업]의 사업계획서 ‘2. 실현 가능성(Solution)’ 중 ‘개발·구체화 계획과 협약기간 내 일정’ 부분을 고도화해 주세요.\n\n' +
        '[내 사업]\n' + ctx + '\n\n' +
        '[현재 초안 — 2. 실현 가능성(Solution)]\n' +
        '- Q3. 어떻게 만들고 출시할 건가요?: ' + orEmpty(s.s1) + '\n' +
        '- Q4. 다른 것과 뭐가 다른가요?: ' + orEmpty(s.s2) + '\n\n' +
        '[심사위원이 보는 포인트]\n' +
        '- 협약기간(보통 8개월 이내) 안에 끝낼 수 있는 일만 적혀 있는가 — 끝낼 수 없는 계획은 3장(성장전략) 로드맵으로 넘겨야 한다\n' +
        '- 일정과 산출물(만들 것의 형태·수량)이 구체적인가\n' +
        '- 개발·구체화 계획이 숫자와 자료로 뒷받침되는가\n\n' +
        '[요청]\n' +
        '1. 초안을 ‘월별 일정표(구분 · 추진 내용 · 시기 · 세부 내용)’로 재정리해 주세요. 표는 markdown 표로.\n' +
        '2. 협약기간 안에 끝내기 어려운 항목이 있으면 표시해 주세요.\n' +
        '3. 각 일정 옆에 확인·산출 근거로 쓸 수 있는 자료(견적서·인터뷰·시험 결과 등)의 예를 적어 주세요.\n' +
        '4. 내가 쓴 숫자와 일정은 임의로 바꾸지 말고, 빠진 부분만 [확인 필요]로 표시하세요.\n\n' +
        '[주의] ' + SAFETY + '\n\n' +
        '[출력 형식] markdown 소제목 ① 일정표 ② 기간 내 조정 필요 ③ 근거 자료 예시'
    });

    out.push({
      id: 's2', tag: 'S', title: '실현가능성(S) · 차별성·집행계획',
      desc: '경쟁 비교표와 사업비 집행 근거(수량 × 단가)를 보강해요.',
      text: ROLE + '\n\n아래 [내 사업]의 사업계획서 ‘2. 실현 가능성(Solution)’ 중 ‘차별성·경쟁력 확보 전략’과 ‘정부지원사업비 집행계획’ 부분을 고도화해 주세요.\n\n' +
        '[내 사업]\n' + ctx + '\n\n' +
        '[현재 초안 — 2. 실현 가능성(Solution)]\n' +
        '- Q4. 다른 것과 뭐가 다른가요?: ' + orEmpty(s.s2) + '\n\n' +
        '[심사위원이 보는 포인트]\n' +
        '- 경쟁 제품·기존 대안 2~3개와 가격·기능·채널·대상 고객을 비교표로 보여 주는가\n' +
        '- 차별점이 ‘주장’이 아니라 비교 가능한 사실로 적혀 있는가\n' +
        '- 사업비 집행계획이 비목과 산출 근거(수량 × 단가)로 설명되는가\n\n' +
        '[요청]\n' +
        '1. 경쟁 대안 비교표(항목 · 경쟁 대안 A · 대안 B · 우리 아이템)를 markdown 표로 만들어 주세요. 경쟁사 이름을 모르면 ‘유사 카페 프랜차이즈’처럼 일반명으로 두고 [실제 경쟁사명 확인 필요]라고 표시하세요.\n' +
        '2. 우리 초안의 차별점을 비교표와 연결해 3문장으로 정리해 주세요.\n' +
        '3. 아래 집행 금액을 비목별 산출 근거(수량 × 단가 예시)로 풀어 표로 정리해 주세요. 금액 합계는 바꾸지 말아 주세요.\n' +
        '   - 인건비: ' + fmtWon(inp.labor) + ' / 개발·외주: ' + fmtWon(inp.dev) + ' / 마케팅: ' + fmtWon(inp.marketing) + ' / 재료비: ' + fmtWon(inp.material) + ' (합계 ' + fmtWon(b.itemsSum) + ' / 총 사업비 ' + fmtWon(b.total) + ')\n' +
        '4. 쓸 수 없는 지출(예: 신청자 배우자·직계존비속 인건비)에 해당할 수 있는 항목이 있으면 짚어 주세요.\n\n' +
        '[주의] ' + SAFETY + '\n\n' +
        '[출력 형식] markdown 소제목 ① 경쟁 비교표 ② 차별점 3문장 ③ 집행계획 산출 근거 ④ 주의 항목'
    });

    out.push({
      id: 's3', tag: 'S', title: '성장전략(S) · 수익모델·시장 진입',
      desc: '누가·얼마에·언제마다 내는지 수익 구조와 매출 검산을 다듬어요.',
      text: ROLE + '\n\n아래 [내 사업]의 사업계획서 ‘3. 성장전략(Scale-up)’ 중 ‘목표 시장 진입 전략’과 ‘비즈니스 모델(수익화 모델)’ 부분을 고도화해 주세요.\n\n' +
        '[내 사업]\n' + ctx + '\n\n' +
        '[현재 초안 — 3. 성장전략(Scale-up)]\n' +
        '- Q5. 어떻게 돈을 버나요?: ' + orEmpty(s.s3) + '\n\n' +
        '[심사위원이 보는 포인트]\n' +
        '- 누가 · 무엇에 · 얼마를 · 어떤 주기로 내는지(가격·고객 수·반복 구매)가 맞아떨어지는가\n' +
        '- 시장 규모는 TAM(전체 시장) → SAM(우리가 노릴 시장) → SOM(실제로 팔 수 있는 시장)을 구분하고, 출처·기준 연도·산식이 있는가\n' +
        '- 예상 매출이 ‘고객 수 × 객단가 × 구매 횟수’로 검산되는가\n\n' +
        '[요청]\n' +
        '1. 우리 수익모델을 ‘고객 세그먼트 · 제공 가치 · 가격 · 판매 채널 · 반복 주기’ 표로 정리해 주세요.\n' +
        '2. 아래 숫자로 월 매출 산식을 검산해 주세요: 객단가 ' + fmtWon(inp.price) + ' × 예상 판매량 ' + fmtNum(inp.qty) + '건 = 월 매출 ' + fmtWon(k.monthlyRevenue) + ', 월 고정비 ' + fmtWon(inp.fixed) + ', 건당 변동비 ' + fmtWon(inp.varCost) + ', 월 영업이익 ' + fmtSignedWon(k.monthlyProfit) + '. 숫자가 서로 어긋나면 알려 주세요.\n' +
        '3. TAM·SAM·SOM을 쓸 때 채워야 할 출처와 산식 틀을 제시해 주세요. 확인되지 않은 시장 수치는 지어내지 말고 [확인 필요]로 두세요.\n' +
        '4. 첫 고객을 데려올 현실적인 시장 진입 전략 3가지를 우선순위와 함께 써 주세요.\n\n' +
        '[주의] ' + SAFETY + '\n\n' +
        '[출력 형식] markdown 소제목 ① 수익모델 표 ② 매출 검산 ③ TAM/SAM/SOM ④ 시장 진입 전략 3가지'
    });

    out.push({
      id: 's4', tag: 'S', title: '성장전략(S) · 로드맵·투자·사회적 가치',
      desc: '전체 사업단계 일정과 투자유치·사회적 가치(ESG) 계획을 보강해요.',
      text: ROLE + '\n\n아래 [내 사업]의 사업계획서 ‘3. 성장전략(Scale-up)’ 중 ‘투자유치 전략 · 전체 사업단계 로드맵 · 중장기 사회적 가치 도입계획’을 고도화해 주세요.\n\n' +
        '[내 사업]\n' + ctx + '\n\n' +
        '[현재 초안 — 3. 성장전략(Scale-up)]\n' +
        '- Q6. 어떻게 더 키울 건가요?: ' + orEmpty(s.s4) + '\n\n' +
        '[심사위원이 보는 포인트]\n' +
        '- 협약기간 이후까지 이어지는 전체 사업단계 일정이 현실적인가\n' +
        '- 자금조달 방안(정부지원사업비 다음에 쓸 돈: 매출 · 투자 · 후속 지원사업 · 대출)이 시기·금액과 함께 있는가\n' +
        '- 환경(E) · 사회(S) · 지배구조(G) 측면의 사회적 가치 계획이 내 아이템과 관련 있는가\n\n' +
        '[요청]\n' +
        '1. ‘전체 사업단계 일정표(구분 · 추진 내용 · 시기 · 세부 내용)’를 1년 차~3년 차까지 markdown 표로 만들어 주세요. 첫 8개월은 협약기간 안의 일로 맞춰 주세요.\n' +
        '2. 자금조달 방안을 ‘시기 · 방법 · 금액 · 근거’ 표로 정리해 주세요. 확인되지 않은 금액은 [확인 필요]로 두세요.\n' +
        '3. 우리 아이템에 맞는 사회적 가치 계획을 환경·사회·지배구조별로 1줄씩 제안해 주세요.\n\n' +
        '[주의] ' + SAFETY + '\n\n' +
        '[출력 형식] markdown 소제목 ① 전체 일정표 ② 자금조달 방안 ③ 사회적 가치 계획'
    });

    out.push({
      id: 't', tag: 'T', title: '팀 구성(T) · 대표·팀·협력사',
      desc: '대표 역량과 팀 구성·협력 방안을 강점 중심으로 정리해요.',
      text: ROLE + '\n\n아래 [내 사업]의 사업계획서 ‘4. 팀 구성(Team)’ 초안을 고도화해 주세요.\n\n' +
        '[내 사업]\n' + ctx + '\n\n' +
        '[현재 초안 — 4. 팀 구성(Team)]\n' +
        '- Q7. 대표(나)는 무엇을 잘하나요?: ' + orEmpty(s.t1) + '\n' +
        '- Q8. 함께할 팀원·협력사가 있나요?: ' + orEmpty(s.t2) + '\n\n' +
        '[심사위원이 보는 포인트]\n' +
        '- 대표의 경력·기술·노하우가 ‘이 아이템을 개발·구체화할 능력’으로 이어서 설명되는가\n' +
        '- 팀 구성(안)이 일정표의 담당 업무와 짝이 맞는가 (아직 없는 사람은 ‘예정’과 시기)\n' +
        '- 협력 기관·파트너가 무엇을 맡는지 분명한가\n' +
        '- 생년월일·출신학교 소재지 같은 개인정보는 빼고, 학력은 전공·학위, 직업은 직무 중심으로 적는가\n\n' +
        '[요청]\n' +
        '1. 대표자 역량을 ‘경영 능력 · 경력/학력 · 기술력 · 노하우 · 인적 네트워크’ 순서로 정리해 주세요.\n' +
        '2. ‘팀 구성(안) 표(구분 · 직위 · 담당 업무 · 보유 역량 · 구성 상태)’와 ‘협력 기관 표(파트너명 · 보유 역량 · 협업 방안 · 협력 시기)’를 markdown으로 만들어 주세요. 초안에 없는 사람은 [확인 필요: 채용/협력 계획]으로 표시하세요.\n' +
        '3. 내가 쓴 경력 연수·수상·이수 과정은 바꾸지 말고 표현만 다듬어 주세요.\n\n' +
        '[주의] ' + SAFETY + '\n\n' +
        '[출력 형식] markdown 소제목 ① 대표자 역량 ② 팀 구성(안) 표 ③ 협력 기관 표 ④ 표현 다듬은 팀 구성 문단'
    });

    out.push({
      id: 'pitch', tag: '🎤', title: '1분 피칭 스크립트',
      desc: '발표평가에서 바로 읽을 수 있는 1분 스피치를 말하듯 써요.',
      text: ROLE + '\n\n아래 [내 사업]을 바탕으로 발표평가용 ‘1분 피칭 스크립트’를 써 주세요.\n\n' +
        '[내 사업]\n' + ctx + '\n\n' +
        '[조건]\n' +
        '- 250~300단어 이내, 말하듯 자연스러운 구어체로 써 주세요.\n' +
        '- 구성: ① 고객의 문제(첫 문장) → ② 우리 해결책과 차별점 → ③ 숫자(가격·예상 판매량·월 매출·BEP) → ④ 팀 역량과 실행 계획 → ⑤ 요청(지원금 사용 계획 한 줄).\n' +
        '- 시간 표시(0:00~0:15, 0:15~0:35 …)를 곁들여 5~6단락으로 나눠 주세요.\n' +
        '- [내 사업]에 없는 수치를 지어내지 말고 [확인 필요]로 표시하세요. 과장 표현과 "합격 보장" 같은 말은 쓰지 마세요.\n\n' +
        '[출력 형식] markdown: 시간 표시가 붙은 스크립트 + 마지막에 ‘한 호흡에 외울 핵심 문장 3개’'
    });

    out.push({
      id: 'qa', tag: '❓', title: '예상 질의응답 10개',
      desc: '발표평가에서 나올 만한 질문과 답변 방향을 미리 준비해요.',
      text: ROLE + '\n\n아래 [내 사업]의 발표평가에서 나올 만한 예상 질문 10개와 답변 방향을 만들어 주세요.\n\n' +
        '[내 사업]\n' + ctx + '\n\n' +
        '[질문 영역 — 골고루]\n' +
        '- 문제 인식(시장·근거), 차별성·경쟁력, 수익모델과 숫자(가격·BEP·매출), 사업비 집행의 타당성, 팀 역량과 협력, 위험요인과 대응\n\n' +
        '[요청]\n' +
        '1. 질문 10개를 ‘질문 → 왜 묻는지(심사 포인트) → 답변 방향(2~3문장, 내 초안의 숫자·사실 근거로)’ 형식으로 써 주세요.\n' +
        '2. 답변에 쓸 근거가 초안에 없으면 지어내지 말고 [확인 필요: 준비할 자료]로 표시하세요.\n' +
        '3. 가장 답하기 어려운 질문 2개를 골라, 답변에서 피해야 할 표현도 한 줄씩 알려 주세요.\n\n' +
        '[주의] ' + SAFETY + '\n\n' +
        '[출력 형식] markdown 번호 목록 1~10 + 마지막 ‘어려운 질문 2개’'
    });

    out.push({
      id: 'review', tag: '🔍', title: '전체 초안 심사위원 종합 첨삭',
      desc: 'PSST 전체를 10점 기준으로 점검하고 고칠 순서를 알려 줘요.',
      text: ROLE + '\n\n아래 [내 사업]의 PSST 사업계획서 전체 초안을 심사위원 관점에서 종합 첨삭해 주세요.\n\n' +
        '[내 사업]\n' + ctx + '\n\n' +
        '[전체 초안]\n' +
        '1. 문제 인식(Problem)\n- Q1: ' + orEmpty(s.p1) + '\n- Q2: ' + orEmpty(s.p2) + '\n' +
        '2. 실현 가능성(Solution)\n- Q3: ' + orEmpty(s.s1) + '\n- Q4: ' + orEmpty(s.s2) + '\n' +
        '3. 성장전략(Scale-up)\n- Q5: ' + orEmpty(s.s3) + '\n- Q6: ' + orEmpty(s.s4) + '\n' +
        '4. 팀 구성(Team)\n- Q7: ' + orEmpty(s.t1) + '\n- Q8: ' + orEmpty(s.t2) + '\n\n' +
        '[요청]\n' +
        '1. 항목별 점수(10점 만점): 문제 인식 / 실현 가능성 / 성장전략 / 팀 구성 — 점수와 한 줄 총평.\n' +
        '2. 가장 먼저 고칠 것 3가지(우선순위 순).\n' +
        '3. 숫자 일관성 점검: 총 사업비 ' + fmtWon(b.total) + '와 세부 집행 합계 ' + fmtWon(b.itemsSum) + ' (' + (b.mismatch ? '차이 ' + fmtWon(Math.abs(b.gap)) : '일치') + '), 객단가·변동비·고정비·판매량·BEP·매출 목표가 서로 맞는지, 초안 문장 속 숫자와 계산 수치가 어긋나는 곳이 있는지 짚어 주세요.\n' +
        '4. 심사위원이 감점할 만한 표현(근거 없는 최고·유일·100% 등)을 찾아 고쳐 쓸 문장을 제안해 주세요.\n\n' +
        '[주의] ' + SAFETY + ' 점수는 참고용이며 합격을 예측하지 마세요.\n\n' +
        '[출력 형식] markdown 표(항목별 점수) + 소제목 ② 우선 수정 3가지 ③ 숫자 점검 ④ 표현 점검'
    });

    return out;
  }

  function renderPrompts() {
    var list = document.getElementById('prompt-list');
    if (!list) return;
    var inp = collectCalc(state);
    var b = calcBudget(inp);
    var k = calcBep(inp);
    var prompts = buildPrompts(state, inp, b, k);
    promptCache = {};
    list.innerHTML = prompts.map(function (p) {
      promptCache[p.id] = p.text;
      return '<article class="card prompt-card" data-prompt="' + p.id + '">' +
        '<div class="prompt-head">' +
          '<h3><span class="prompt-tag" aria-hidden="true">' + esc(p.tag) + '</span>' + esc(p.title) + '</h3>' +
          '<button type="button" class="copy-btn" data-copy="' + p.id + '" aria-label="' + esc(p.title) + ' 프롬프트 복사">📋 복사</button>' +
        '</div>' +
        '<p class="prompt-desc">' + esc(p.desc) + '</p>' +
        '<details class="prompt-fold">' +
          '<summary>프롬프트 내용 미리보기<span class="plen">' + fmtNum(p.text.length) + '자 · 내 입력값 반영</span></summary>' +
          '<pre class="prompt-text" id="ptext-' + p.id + '">' + esc(p.text) + '</pre>' +
        '</details>' +
      '</article>';
    }).join('');
  }

  /* =========================================================
   * 6. 미리보기 문서 · 마크다운
   * ======================================================= */
  var DOC_SECTIONS = [
    {
      key: 'p', num: '1', title: '문제 인식', eng: 'Problem',
      qs: [
        ['p1', 'Q1. 누가, 어떤 상황에서 얼마나 불편한가요?'],
        ['p2', 'Q2. 왜 지금 이 아이템이 필요한가요?']
      ]
    },
    {
      key: 's1', num: '2', title: '실현 가능성', eng: 'Solution',
      qs: [
        ['s1', 'Q3. 어떻게 만들고 출시할 건가요?'],
        ['s2', 'Q4. 다른 것과 뭐가 다른가요?']
      ]
    },
    {
      key: 's2', num: '3', title: '성장전략', eng: 'Scale-up',
      qs: [
        ['s3', 'Q5. 어떻게 돈을 버나요?'],
        ['s4', 'Q6. 어떻게 더 키울 건가요?']
      ]
    },
    {
      key: 't', num: '4', title: '팀 구성', eng: 'Team',
      qs: [
        ['t1', 'Q7. 대표(나)는 무엇을 잘하나요?'],
        ['t2', 'Q8. 함께할 팀원·협력사가 있나요?']
      ]
    }
  ];

  var DISCLAIMER = '중소벤처기업부·K-Startup 공식 서비스가 아니며, 작성된 초안과 추정 수치는 참고용입니다. 실제 공고별 양식·자부담 비율은 반드시 해당 연도 공식 공고문을 확인하세요.';

  function buildDocHtml() {
    var s = state;
    var inp = collectCalc(s);
    var b = calcBudget(inp);
    var k = calcBep(inp);
    var goal = GOALS[s.goal] || GOALS.unknown;

    function qa(v) {
      if (v && String(v).trim()) return '<div class="doc-a">' + esc(v) + '</div>';
      return '<div class="doc-a empty">(아직 쓰지 않았어요 — 1번 탭에서 채워 주세요)</div>';
    }
    var secHtml = DOC_SECTIONS.map(function (sec) {
      return '<section class="doc-sec">' +
        '<h2>' + sec.num + '. ' + sec.title + ' (' + sec.eng + ')</h2>' +
        sec.qs.map(function (q) { return '<p class="doc-q">' + q[1] + '</p>' + qa(s[q[0]]); }).join('') +
      '</section>';
    }).join('');

    var budgetRows =
      '<tr><td>정부지원금</td><td>' + fmtWon(b.gov) + '</td><td>' + pctText(b.govRatio) + '</td></tr>' +
      '<tr><td>자부담 현금</td><td>' + fmtWon(b.cash) + '</td><td>' + pctText(b.cashRatio) + '</td></tr>' +
      '<tr><td>자부담 현물</td><td>' + fmtWon(b.inKind) + '</td><td>' + pctText(b.inKindRatio) + '</td></tr>' +
      '<tr class="sum"><td>총 사업비</td><td>' + fmtWon(b.total) + '</td><td>100.0%</td></tr>';

    var itemRows =
      '<tr><td>인건비</td><td>' + fmtWon(b.labor) + '</td><td>' + pctText(b.total > 0 ? b.labor / b.total : 0) + '</td></tr>' +
      '<tr><td>개발·외주</td><td>' + fmtWon(b.dev) + '</td><td>' + pctText(b.total > 0 ? b.dev / b.total : 0) + '</td></tr>' +
      '<tr><td>마케팅</td><td>' + fmtWon(b.marketing) + '</td><td>' + pctText(b.total > 0 ? b.marketing / b.total : 0) + '</td></tr>' +
      '<tr><td>재료비</td><td>' + fmtWon(b.material) + '</td><td>' + pctText(b.total > 0 ? b.material / b.total : 0) + '</td></tr>' +
      '<tr class="sum"><td>세부 집행 합계</td><td>' + fmtWon(b.itemsSum) + '</td><td>' + pctText(b.itemsRatio) + '</td></tr>';

    var matchLine = b.mismatch
      ? '※ 세부 집행 합계가 총 사업비와 ' + fmtWon(Math.abs(b.gap)) + (b.gap > 0 ? ' 차이(덜 배분)' : ' 초과 배분') + ' 나요 — 2번 탭에서 맞춰 주세요.'
      : '※ 세부 집행 합계가 총 사업비와 일치합니다.';

    var bepRows =
      '<tr><td>객단가</td><td>' + fmtWon(inp.price) + '</td></tr>' +
      '<tr><td>건당 변동비</td><td>' + fmtWon(inp.varCost) + '</td></tr>' +
      '<tr><td>건당 공헌이익 (공헌이익률)</td><td>' + fmtWon(k.unitContribution) + ' (' + pctText(k.contributionRate) + ')</td></tr>' +
      '<tr><td>월 고정비</td><td>' + fmtWon(inp.fixed) + '</td></tr>' +
      '<tr><td>예상 판매량 (월)</td><td>' + fmtNum(inp.qty) + '건</td></tr>' +
      '<tr><td>월 매출</td><td>' + fmtWon(k.monthlyRevenue) + '</td></tr>' +
      '<tr class="sum"><td>월 영업이익</td><td>' + fmtSignedWon(k.monthlyProfit) + '</td></tr>' +
      '<tr><td>BEP 판매량 (월)</td><td>' + bepQtyText(k) + '</td></tr>' +
      '<tr><td>BEP 매출 (이론값)</td><td>' + (k.bepRevenue === null ? '계산 불가' : fmtWon(k.bepRevenue)) + '</td></tr>' +
      '<tr><td>회수 대상 초기 투자금 (자부담 현금 + 기타)</td><td>' + fmtWon(k.initInvest) + '</td></tr>' +
      '<tr><td>자금 회수 기간</td><td>' + paybackText(k) + '</td></tr>';

    return '' +
      '<header class="doc-head">' +
        '<p class="doc-kicker">2027 PSST 사업계획서 · 초안 (참고용) · 기준일 ' + todayStr() + '</p>' +
        '<h1>' + esc(s.name || '사업명 미정') + '</h1>' +
        '<p class="doc-oneline">' + esc(s.oneLiner || '한 줄 소개를 입력해 주세요.') + '</p>' +
        '<table class="doc-meta">' +
          '<tr><th>업종</th><td>' + esc(s.industry || '—') + '</td></tr>' +
          '<tr><th>목표 지원사업</th><td>' + esc(goal.label) + '</td></tr>' +
          '<tr><th>사업비 요약</th><td>총 ' + fmtWon(b.total) + ' (정부 ' + fmtWon(b.gov) + ' · 현금 ' + fmtWon(b.cash) + ' · 현물 ' + fmtWon(b.inKind) + ')</td></tr>' +
          '<tr><th>손익 요약</th><td>월 매출 ' + fmtWon(k.monthlyRevenue) + ' · 월 영업이익 ' + fmtSignedWon(k.monthlyProfit) + ' · BEP ' + bepQtyText(k) + ' · 회수 ' + paybackText(k) + '</td></tr>' +
        '</table>' +
      '</header>' +
      secHtml +
      '<section class="doc-money">' +
        '<h2>사업비 · 자금 계획</h2>' +
        '<table class="dt"><thead><tr><th>사업비 구성</th><th>금액</th><th>비율</th></tr></thead><tbody>' + budgetRows + '</tbody></table>' +
        '<table class="dt"><thead><tr><th>세부 집행 계획</th><th>금액</th><th>사업비 대비</th></tr></thead><tbody>' + itemRows + '</tbody></table>' +
        '<p class="doc-kicker">' + matchLine + '</p>' +
        '<h2 style="margin-top:16px">손익분기점(BEP) · 자금 회수 요약</h2>' +
        '<table class="dt keep"><thead><tr><th>항목</th><th>값</th></tr></thead><tbody>' + bepRows + '</tbody></table>' +
        '<p class="doc-kicker">※ 위 수치는 입력한 가정으로 계산한 추정치이며, 실제 공고 기준·시장 상황에 따라 달라질 수 있습니다.</p>' +
      '</section>' +
      '<footer class="doc-foot">' +
        '<p>※ 이 문서는 ‘2027 PSST 사업계획서 작성기’로 만든 참고용 초안입니다. ' + DISCLAIMER + '</p>' +
      '</footer>';
  }

  function buildMarkdown() {
    var s = state;
    var inp = collectCalc(s);
    var b = calcBudget(inp);
    var k = calcBep(inp);
    var goal = GOALS[s.goal] || GOALS.unknown;
    var L = [];
    L.push('# 2027 PSST 사업계획서 — ' + (s.name || '사업명 미정'));
    L.push('');
    if (s.oneLiner) { L.push('> ' + s.oneLiner); L.push(''); }
    L.push('| 구분 | 내용 |');
    L.push('|---|---|');
    L.push('| 업종 | ' + (s.industry || '—') + ' |');
    L.push('| 목표 지원사업 | ' + goal.label + ' |');
    L.push('| 작성일 | ' + todayStr() + ' |');
    L.push('');
    DOC_SECTIONS.forEach(function (sec) {
      L.push('## ' + sec.num + '. ' + sec.title + ' (' + sec.eng + ')');
      L.push('');
      sec.qs.forEach(function (q) {
        L.push('**' + q[1] + '**');
        L.push('');
        L.push((s[q[0]] && String(s[q[0]]).trim()) ? String(s[q[0]]).trim() : '_(아직 쓰지 않았어요)_');
        L.push('');
      });
    });
    L.push('## 사업비 · 자금 계획');
    L.push('');
    L.push('| 사업비 구성 | 금액 | 비율 |');
    L.push('|---|---:|---:|');
    L.push('| 정부지원금 | ' + fmtWon(b.gov) + ' | ' + pctText(b.govRatio) + ' |');
    L.push('| 자부담 현금 | ' + fmtWon(b.cash) + ' | ' + pctText(b.cashRatio) + ' |');
    L.push('| 자부담 현물 | ' + fmtWon(b.inKind) + ' | ' + pctText(b.inKindRatio) + ' |');
    L.push('| **총 사업비** | **' + fmtWon(b.total) + '** | 100.0% |');
    L.push('');
    L.push('| 세부 집행 계획 | 금액 | 사업비 대비 |');
    L.push('|---|---:|---:|');
    L.push('| 인건비 | ' + fmtWon(b.labor) + ' | ' + pctText(b.total > 0 ? b.labor / b.total : 0) + ' |');
    L.push('| 개발·외주 | ' + fmtWon(b.dev) + ' | ' + pctText(b.total > 0 ? b.dev / b.total : 0) + ' |');
    L.push('| 마케팅 | ' + fmtWon(b.marketing) + ' | ' + pctText(b.total > 0 ? b.marketing / b.total : 0) + ' |');
    L.push('| 재료비 | ' + fmtWon(b.material) + ' | ' + pctText(b.total > 0 ? b.material / b.total : 0) + ' |');
    L.push('| **세부 집행 합계** | **' + fmtWon(b.itemsSum) + '** | ' + pctText(b.itemsRatio) + ' |');
    L.push('');
    L.push(b.mismatch
      ? '※ 세부 집행 합계가 총 사업비와 ' + fmtWon(Math.abs(b.gap)) + (b.gap > 0 ? ' 차이(덜 배분)' : ' 초과 배분') + ' 나요.'
      : '※ 세부 집행 합계가 총 사업비와 일치합니다.');
    L.push('');
    L.push('## 손익분기점(BEP) · 자금 회수 요약');
    L.push('');
    L.push('| 항목 | 값 |');
    L.push('|---|---:|');
    L.push('| 객단가 | ' + fmtWon(inp.price) + ' |');
    L.push('| 건당 변동비 | ' + fmtWon(inp.varCost) + ' |');
    L.push('| 건당 공헌이익 (공헌이익률) | ' + fmtWon(k.unitContribution) + ' (' + pctText(k.contributionRate) + ') |');
    L.push('| 월 고정비 | ' + fmtWon(inp.fixed) + ' |');
    L.push('| 예상 판매량 (월) | ' + fmtNum(inp.qty) + '건 |');
    L.push('| 월 매출 | ' + fmtWon(k.monthlyRevenue) + ' |');
    L.push('| 월 영업이익 | ' + fmtSignedWon(k.monthlyProfit) + ' |');
    L.push('| BEP 판매량 (월) | ' + bepQtyText(k) + ' |');
    L.push('| BEP 매출 (이론값) | ' + (k.bepRevenue === null ? '계산 불가' : fmtWon(k.bepRevenue)) + ' |');
    L.push('| 회수 대상 초기 투자금 | ' + fmtWon(k.initInvest) + ' |');
    L.push('| 자금 회수 기간 | ' + paybackText(k) + ' |');
    L.push('');
    L.push('---');
    L.push('※ 이 문서는 ‘2027 PSST 사업계획서 작성기’로 만든 참고용 초안입니다. ' + DISCLAIMER);
    return L.join('\n');
  }

  function renderPreviewInner() {
    var el = document.getElementById('print-doc');
    if (el) el.innerHTML = buildDocHtml();
  }

  /* =========================================================
   * 7. 완성도 · 단계 표시 · 입력 동기화
   * ======================================================= */
  function fieldDone(v, minLen) { return String(v || '').trim().length >= minLen; }

  function calcCompletion() {
    var items = [
      fieldDone(state.name, 2), fieldDone(state.oneLiner, 5), !!state.industry, !!state.goal,
      fieldDone(state.p1, MIN_CHARS), fieldDone(state.p2, MIN_CHARS),
      fieldDone(state.s1, MIN_CHARS), fieldDone(state.s2, MIN_CHARS),
      fieldDone(state.s3, MIN_CHARS), fieldDone(state.s4, MIN_CHARS),
      fieldDone(state.t1, MIN_CHARS), fieldDone(state.t2, MIN_CHARS)
    ];
    var done = items.filter(Boolean).length;
    return { done: done, total: items.length, pct: Math.round(100 * done / items.length) };
  }

  function updateCounts() {
    var ids = [['cc-p1', 'p1'], ['cc-p2', 'p2'], ['cc-s1', 's1'], ['cc-s2', 's2'], ['cc-s3', 's3'], ['cc-s4', 's4'], ['cc-t1', 't1'], ['cc-t2', 't2']];
    ids.forEach(function (pair) {
      var len = String(state[pair[1]] || '').trim().length;
      var el = document.getElementById(pair[0]);
      if (!el) return;
      el.textContent = len + '자';
      el.classList.toggle('good', len >= 80);
      el.classList.toggle('low', len > 0 && len < MIN_CHARS);
      el.title = '80자 이상 권장';
    });
    var secIds = [['count-p', ['p1', 'p2']], ['count-s', ['s1', 's2']], ['count-s2', ['s3', 's4']], ['count-t', ['t1', 't2']]];
    secIds.forEach(function (pair) {
      var n = pair[1].filter(function (k) { return String(state[k] || '').trim().length >= MIN_CHARS; }).length;
      var el = document.getElementById(pair[0]);
      if (!el) return;
      el.textContent = n + '/2';
      el.classList.toggle('full', n === 2);
    });
  }

  function updateSteps() {
    var comp = calcCompletion();
    var inp = collectCalc(state);
    var b = calcBudget(inp);
    var budgetDone = b.total > 0 && !b.mismatch && !b.selfShort && !b.cashShort && !b.ratioInvalid;
    var doneMap = { 1: comp.pct >= 60, 2: budgetDone, 3: comp.pct >= 60, 4: comp.done > 0 };
    [1, 2, 3, 4].forEach(function (n) {
      var btn = document.getElementById('step-' + n);
      if (btn) btn.classList.toggle('done', !!doneMap[n]);
    });
    var bar = document.getElementById('progress-bar');
    var pct = document.getElementById('progress-pct');
    var prog = document.getElementById('progress');
    var note = document.getElementById('progress-note');
    if (bar) bar.style.width = comp.pct + '%';
    if (pct) pct.textContent = comp.pct + '%';
    if (prog) prog.setAttribute('aria-valuenow', String(comp.pct));
    if (note) note.textContent = comp.total + '개 항목 중 ' + comp.done + '개 입력 완료' + (comp.pct === 100 ? ' — 모든 항목을 채웠어요! 이제 2번 자금 계산으로 넘어가세요.' : '');
  }

  function renderRatioNote() {
    var goal = GOALS[state.goal] || GOALS.unknown;
    var note = document.getElementById('ratio-base-note');
    if (note) {
      note.innerHTML = '<b>' + esc(goal.label) + ' 기준</b> — ' + esc(goal.baseNote) +
        ' ' + (state.ratioManual ? '<span class="badge dec">직접 입력</span>' : '<span class="badge est">예시 기본값</span>');
    }
  }

  function updateDerived() {
    updateCounts();
    updateSteps();
    renderRatioNote();
    renderPreviewInner();
    if (currentTab === 2) renderFinance();
    if (currentTab === 3) renderPrompts();
  }

  function syncAllInputs() {
    TEXT_FIELDS.forEach(function (pair) {
      var el = document.getElementById(pair[0]);
      if (el) el.value = state[pair[1]] || '';
    });
    SELECT_FIELDS.forEach(function (pair) {
      var el = document.getElementById(pair[0]);
      if (el) el.value = state[pair[1]] || '';
    });
    AMOUNT_FIELDS.forEach(function (pair) {
      var el = document.getElementById(pair[0]);
      if (!el) return;
      var val = state[pair[1]];
      el.value = (val === null || val === undefined) ? '' : String(val);
      var isPct = (pair[1] === 'minSelfPct' || pair[1] === 'minCashPct');
      var p = isPct ? parseDec(el.value) : parseNum(el.value);
      var wrap = el.closest('.input-wrap');
      if (wrap) wrap.classList.toggle('neg', !!p.neg);
    });
    document.querySelectorAll('.sample-btn').forEach(function (btn) {
      btn.classList.toggle('active', btn.getAttribute('data-sample') === state.sampleKey);
    });
  }

  /* =========================================================
   * 8. 저장 · 초기화 · 샘플 · 탭
   * ======================================================= */
  function saveState() {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(state));
      var el = document.getElementById('save-status');
      if (el) {
        el.textContent = '✓ 자동 저장됨 · ' + timeLabel(new Date());
        el.classList.add('saved');
      }
    } catch (e) {
      var el2 = document.getElementById('save-status');
      if (el2) el2.textContent = '저장 불가 — 브라우저 저장소가 막혀 있어요';
    }
  }

  function loadState() {
    try {
      var raw = localStorage.getItem(STORAGE_KEY);
      if (!raw) return null;
      var obj = JSON.parse(raw);
      if (!obj || typeof obj !== 'object') return null;
      var base = SAMPLES.cafe.state;
      var out = {};
      Object.keys(base).forEach(function (k) {
        out[k] = (typeof obj[k] === 'string') ? obj[k] : base[k];
      });
      out.ratioManual = !!obj.ratioManual;
      out.sampleKey = (typeof obj.sampleKey === 'string' && SAMPLES[obj.sampleKey]) ? obj.sampleKey : null;
      return out;
    } catch (e) { return null; }
  }

  function loadSample(key) {
    var smp = SAMPLES[key] || SAMPLES.cafe;
    state = cloneState(smp.state);
    state.sampleKey = key;
    state.ratioManual = false;
    syncAllInputs();
    saveState();
    updateDerived();
    renderTab(currentTab);
    toast('‘' + smp.label + '’ 예시를 채웠어요. 마음껏 고쳐 쓰세요.');
  }

  function requestReset() {
    var msg = '정말 모든 입력 내용을 지우고 처음 예시(동네 카페)로 되돌릴까요?\n지금까지 적은 내용은 되돌릴 수 없어요.';
    if (window.confirm(msg)) {
      loadSample('cafe');
      toast('처음 예시로 되돌렸어요.');
    }
  }

  function setGoal(goalId) {
    var g = GOALS[goalId] || GOALS.unknown;
    state.goal = g.id;
    state.minSelfPct = String(g.minSelfPct);
    state.minCashPct = String(g.minCashPct);
    state.ratioManual = false;
    SELECT_FIELDS.forEach(function (pair) {
      if (pair[1] === 'goal') {
        var el = document.getElementById(pair[0]);
        if (el) el.value = g.id;
      }
    });
    var ms = document.getElementById('f-minself');
    var mc = document.getElementById('f-mincash');
    if (ms) ms.value = state.minSelfPct;
    if (mc) mc.value = state.minCashPct;
    saveState();
    updateDerived();
  }

  function setTab(n) {
    n = Number(n) || 1;
    currentTab = n;
    for (var i = 1; i <= 4; i++) {
      var tab = document.getElementById('tab-' + i);
      var panel = document.getElementById('panel-' + i);
      var on = (i === n);
      if (tab) {
        tab.classList.toggle('active', on);
        tab.setAttribute('aria-selected', on ? 'true' : 'false');
        tab.tabIndex = on ? 0 : -1;
      }
      if (panel) panel.hidden = !on;
    }
    document.querySelectorAll('.step-btn').forEach(function (b) {
      var on = Number(b.getAttribute('data-tab')) === n;
      b.classList.toggle('active', on);
      if (on) b.setAttribute('aria-current', 'step'); else b.removeAttribute('aria-current');
    });
    renderTab(n);
    updateSteps();
    var main = document.getElementById('main');
    if (main && typeof window.scrollTo === 'function') {
      var y = main.getBoundingClientRect().top + window.pageYOffset - 66;
      try { window.scrollTo({ top: Math.max(0, y), left: 0, behavior: 'instant' }); }
      catch (e) { window.scrollTo(0, Math.max(0, y)); }
    }
  }

  function renderTab(n) {
    if (n === 2) renderFinance();
    else if (n === 3) renderPrompts();
    else if (n === 4) renderPreviewInner();
  }

  /* =========================================================
   * 9. 복사 · 다운로드 · toast
   * ======================================================= */
  function toast(msg) {
    var el = document.getElementById('toast');
    if (!el) {
      el = document.createElement('div');
      el.id = 'toast';
      el.className = 'toast';
      el.setAttribute('role', 'status');
      document.body.appendChild(el);
    }
    el.textContent = msg;
    el.classList.add('show');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { el.classList.remove('show'); }, 2400);
  }

  function fallbackCopy(text) {
    try {
      var ta = document.createElement('textarea');
      ta.value = text;
      ta.setAttribute('readonly', '');
      ta.style.position = 'fixed';
      ta.style.top = '-1000px';
      ta.style.opacity = '0';
      document.body.appendChild(ta);
      ta.select();
      ta.setSelectionRange(0, text.length);
      var ok = document.execCommand('copy');
      document.body.removeChild(ta);
      return !!ok;
    } catch (e) { return false; }
  }

  function copyText(text, cb) {
    function done(ok) { if (cb) cb(ok); }
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(function () { done(true); }, function () { done(fallbackCopy(text)); });
    } else {
      done(fallbackCopy(text));
    }
  }

  function downloadMarkdown() {
    var md = buildMarkdown();
    var safeName = String(state.name || '초안').replace(/[\\/:*?"<>|]/g, '').trim().replace(/\s+/g, '_').slice(0, 40) || '초안';
    var filename = 'PSST_사업계획서_' + safeName + '.md';
    try {
      var blob = new Blob([md], { type: 'text/markdown;charset=utf-8' });
      var url = URL.createObjectURL(blob);
      var a = document.createElement('a');
      a.href = url;
      a.download = filename;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      setTimeout(function () { URL.revokeObjectURL(url); }, 1500);
      setCopyFeedback('✓ .md 파일을 내려받았어요: ' + filename);
      toast('.md 파일을 내려받았어요.');
    } catch (e) {
      toast('다운로드를 시작하지 못했어요 — 마크다운 복사를 이용해 주세요.');
    }
  }

  function setCopyFeedback(msg) {
    var fb = document.getElementById('copy-feedback');
    if (fb) fb.textContent = msg || '';
  }

  /* =========================================================
   * 10. 이벤트 바인딩 · 초기화
   * ======================================================= */
  function bindEvents() {
    TEXT_FIELDS.forEach(function (pair) {
      var el = document.getElementById(pair[0]);
      if (!el) return;
      el.addEventListener('input', function () {
        state[pair[1]] = el.value;
        saveState();
        updateDerived();
      });
    });

    SELECT_FIELDS.forEach(function (pair) {
      var el = document.getElementById(pair[0]);
      if (!el) return;
      el.addEventListener('change', function () {
        if (pair[1] === 'goal') {
          setGoal(el.value);
        } else {
          state[pair[1]] = el.value;
          saveState();
          updateDerived();
        }
      });
    });

    AMOUNT_FIELDS.forEach(function (pair) {
      var el = document.getElementById(pair[0]);
      if (!el) return;
      var key = pair[1];
      var isPct = (key === 'minSelfPct' || key === 'minCashPct');
      var wrap = el.closest('.input-wrap');
      el.addEventListener('input', function () {
        state[key] = el.value;
        if (isPct) state.ratioManual = true;
        var p = isPct ? parseDec(el.value) : parseNum(el.value);
        if (wrap) wrap.classList.toggle('neg', !!p.neg);
        saveState();
        updateDerived();
      });
      el.addEventListener('blur', function () {
        var raw = el.value.trim();
        if (raw === '') return;
        var p = isPct ? parseDec(raw) : parseNum(raw);
        if (p.neg || p.invalid) return; // 경고가 보이도록 입력 그대로 둠
        var formatted = isPct ? String(p.value) : fmtNum(p.value);
        el.value = formatted;
        state[key] = formatted;
        if (wrap) wrap.classList.remove('neg');
        saveState();
        updateDerived();
      });
    });

    /* 샘플 · 초기화 버튼 */
    document.querySelectorAll('.sample-btn').forEach(function (btn) {
      btn.addEventListener('click', function () { loadSample(btn.getAttribute('data-sample')); });
    });
    var r1 = document.getElementById('reset-btn');
    var r2 = document.getElementById('reset-btn-2');
    if (r1) r1.addEventListener('click', requestReset);
    if (r2) r2.addEventListener('click', requestReset);

    /* 탭 · 단계 버튼 */
    document.querySelectorAll('.tab').forEach(function (tab) {
      tab.addEventListener('click', function () { setTab(tab.getAttribute('data-tab')); });
      tab.addEventListener('keydown', function (ev) {
        if (ev.key !== 'ArrowRight' && ev.key !== 'ArrowLeft') return;
        var cur = Number(tab.getAttribute('data-tab'));
        var next = ev.key === 'ArrowRight' ? (cur % 4) + 1 : ((cur + 2) % 4) + 1;
        var nextTab = document.getElementById('tab-' + next);
        if (nextTab) { nextTab.focus(); setTab(next); }
      });
    });
    document.querySelectorAll('.step-btn').forEach(function (b) {
      b.addEventListener('click', function () { setTab(b.getAttribute('data-tab')); });
    });

    /* 프롬프트 복사 (이벤트 위임) */
    var plist = document.getElementById('prompt-list');
    if (plist) {
      plist.addEventListener('click', function (ev) {
        var btn = ev.target.closest ? ev.target.closest('.copy-btn') : null;
        if (!btn) return;
        var id = btn.getAttribute('data-copy');
        var text = promptCache[id];
        if (!text) return;
        copyText(text, function (ok) {
          if (ok) {
            btn.textContent = '✓ 복사됨';
            btn.classList.add('copied');
            toast('프롬프트를 복사했어요. AI 챗에 붙여넣어 보세요.');
            setTimeout(function () { btn.textContent = '📋 복사'; btn.classList.remove('copied'); }, 1800);
          } else {
            toast('복사가 막혔어요 — 내용을 펼쳐 직접 선택해 복사해 주세요.');
          }
        });
      });
    }

    /* 내보내기 버튼 */
    var bp = document.getElementById('btn-print');
    if (bp) bp.addEventListener('click', function () { window.print(); });
    var bc = document.getElementById('btn-md-copy');
    if (bc) bc.addEventListener('click', function () {
      copyText(buildMarkdown(), function (ok) {
        if (ok) { setCopyFeedback('✓ 마크다운 전체를 복사했어요. 노션·구글 문서에 붙여넣어 보세요.'); toast('마크다운 전체를 복사했어요.'); }
        else { setCopyFeedback('복사가 막혔어요 — .md 파일 다운로드를 이용해 주세요.'); toast('복사가 막혔어요.'); }
      });
    });
    var bd = document.getElementById('btn-md-download');
    if (bd) bd.addEventListener('click', downloadMarkdown);
  }

  function init() {
    var loaded = loadState();
    if (loaded) {
      state = loaded;
    } else {
      state = cloneState(SAMPLES.cafe.state);
      state.sampleKey = 'cafe';
      state.ratioManual = false;
    }
    syncAllInputs();
    bindEvents();
    updateDerived();
  }

  /* 테스트·검산용 공개 (계산 엔진) */
  window.PSSTCalc = {
    parseNum: parseNum,
    parseDec: parseDec,
    collectCalc: collectCalc,
    calcBudget: calcBudget,
    calcBep: calcBep,
    ceilToManwon: ceilToManwon,
    buildPrompts: buildPrompts,
    buildMarkdown: buildMarkdown,
    buildDocHtml: buildDocHtml,
    GOALS: GOALS,
    SAMPLES: SAMPLES,
    STORAGE_KEY: STORAGE_KEY,
    getState: function () { return state; }
  };

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
