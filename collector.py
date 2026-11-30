"""
다자금 자동 수집·갱신 엔진
- 기업마당(공공데이터포털) 지원사업 API를 긁어와서
- 지역/나이/성별/업종/카테고리 태그로 정규화하고
- 직전 데이터와 비교(diff)해서 NEW / 마감 처리한 뒤
- dajageum.json 한 파일로 저장한다. (앱이 이 파일을 받아서 보여줌)

환경변수:
  DJ_API_KEY   : 공공데이터포털에서 발급받은 인증키(필수)
  DJ_API_URL   : 지원사업 목록 API 엔드포인트(활용신청 페이지의 '요청주소')
                 미지정 시 기업마당 공식 오픈API를 사용한다.
"""

import os
import re
import json
import time
import datetime
import urllib.parse
import urllib.request

API_KEY = os.environ.get("DJ_API_KEY", "").strip()
# 중소벤처기업부_중소기업 지원사업 공고 조회 서비스 (공공데이터포털 1421000) — 대표님 발급 엔드포인트
# (GitHub Actions에서 DJ_API_URL 시크릿이 비어 있으면 빈 문자열이 들어오므로 기본값으로 되돌린다)
DEFAULT_API_URL = "https://apis.data.go.kr/1421000/bizinfo/pblancBsnsService"
API_URL = (os.environ.get("DJ_API_URL") or DEFAULT_API_URL).strip() or DEFAULT_API_URL
# 서비스 기본주소에 붙는 오퍼레이션 후보 (앞에서부터 시도해 공고가 나오는 것을 사용)
OP_CANDIDATES = ["", "/getBizinfoList", "/getPblancBsnsList", "/getList", "/getpblancList"]
OUT = os.environ.get("DJ_OUT", "dajageum.json")
TODAY = datetime.date.today()

# ---- 카테고리 추론 (제목/분야 키워드 → 앱 카테고리 키) ----
CAT_RULES = [
    ("pre",    ["예비창업", "예창패", "재도전", "재창업", "중장년 기술창업"]),
    ("early",  ["초기창업", "초창패", "1인 창조", "창업기업", "스타트업"]),
    ("leap",   ["창업도약", "도약패키지", "스케일업"]),
    ("rnd",    ["r&d", "연구개발", "기술개발", "기술혁신", "실증", "상용화"]),
    ("angel",  ["tips", "팁스", "엔젤", "투자매칭", "벤처투자", "ir", "투자연계"]),
    ("women",  ["여성"]),
    ("youth",  ["청년", "만 39세", "39세 이하", "만39세"]),
    ("artist", ["예술인", "창작", "문화예술", "콘텐츠 창작"]),
    ("small",  ["소상공인", "소공인", "자영업"]),
    ("loan",   ["융자", "보증", "대출", "정책자금", "운전자금", "시설자금"]),
]
REGIONS = ["서울", "인천", "경기", "부산", "대구", "광주", "대전", "울산", "강원",
           "충북", "충남", "전북", "전남", "경북", "경남", "제주", "세종"]


def _req(url):
    r = urllib.request.Request(url, headers={"User-Agent": "dajageum/1.0"})
    with urllib.request.urlopen(r, timeout=30) as resp:
        return resp.read().decode("utf-8", "replace")


def _first(d, *keys):
    for k in keys:
        v = d.get(k)
        if v not in (None, "", "null"):
            return str(v).strip()
    return ""


def _call(base, page, per):
    q = {
        "crtfcKey": API_KEY, "ServiceKey": API_KEY, "serviceKey": API_KEY,
        "returnType": "json", "dataType": "json", "type": "json", "_type": "json",
        "searchCnt": per, "numOfRows": per, "pageUnit": per,
        "pageNo": page, "pageIndex": page,
    }
    url = base + ("&" if "?" in base else "?") + urllib.parse.urlencode(q)
    raw = _req(url)
    return json.loads(raw)


def _find_working_base():
    """오퍼레이션 후보를 돌려 실제로 공고가 나오는 주소를 찾는다."""
    for op in OP_CANDIDATES:
        base = API_URL.rstrip("/") + op
        try:
            data = _call(base, 1, 10)
            if _extract_items(data):
                print(f"[info] 사용 엔드포인트: {base}")
                return base
        except Exception as e:
            print(f"[warn] 후보 실패 {base}: {e}")
    return None


def fetch_all():
    """API를 페이지 단위로 끝까지 가져온다."""
    base = _find_working_base()
    if not base:
        print("[error] 공고를 반환하는 엔드포인트를 찾지 못했습니다. 인증키/주소를 확인하세요.")
        return []
    items, page, per = [], 1, 100
    while page <= 60:  # 안전 상한 (최대 6000건)
        try:
            data = _call(base, page, per)
        except Exception as e:
            print(f"[warn] page {page} 요청 실패: {e}")
            break
        batch = _extract_items(data)
        if not batch:
            break
        items.extend(batch)
        print(f"[info] page {page}: +{len(batch)}건 (누적 {len(items)})")
        if len(batch) < per:
            break
        page += 1
        time.sleep(0.4)
    return items


def _extract_items(data):
    """여러 응답 구조에서 item 리스트를 찾아낸다."""
    if isinstance(data, list):
        return data
    for path in (("jsonArray",), ("items",), ("item",),
                 ("response", "body", "items", "item"),
                 ("response", "body", "items"), ("result",), ("data",)):
        cur = data
        ok = True
        for k in path:
            if isinstance(cur, dict) and k in cur:
                cur = cur[k]
            else:
                ok = False
                break
        if ok and cur:
            return cur if isinstance(cur, list) else [cur]
    return []


def parse_period(s):
    """'20261127 ~ 20261218' / '2026-11-27~2026-12-18' → (start, end) ISO."""
    if not s:
        return None, None
    nums = re.findall(r"(\d{4})[.\-/]?(\d{2})[.\-/]?(\d{2})", s)
    dates = [f"{y}-{m}-{d}" for (y, m, d) in nums]
    if len(dates) >= 2:
        return dates[0], dates[1]
    if len(dates) == 1:
        return dates[0], None  # 단일 날짜는 시작일로 보고, 마감일은 상시/미정 처리
    return None, None


def guess_cat(text):
    t = text.lower()
    for key, words in CAT_RULES:
        for w in words:
            if w.lower() in t:
                return key
    return "early"


def guess_region(text):
    for r in REGIONS:
        if r in text:
            return r
    return "전국"


def guess_age(text):
    m = re.search(r"만?\s*(\d{2})\s*세\s*이하", text)
    if m:
        return None, int(m.group(1))
    if "39세" in text or "청년" in text:
        return None, 39
    if "중장년" in text or "40세 이상" in text:
        return 40, None
    return None, None


def guess_gender(text):
    return "female" if ("여성" in text and "남녀" not in text) else "all"


def normalize(raw):
    out = []
    for it in raw:
        if not isinstance(it, dict):
            continue
        title = _first(it, "pblancNm", "지원사업명", "제목", "title", "bsnsNm", "사업명")
        if not title:
            continue
        org = _first(it, "jrsdInsttNm", "excInsttNm", "담당기관명", "주관기관", "rceptInstNm", "org")
        period = _first(it, "reqstBeginEndDe", "접수기간", "rceptPd", "신청기간", "period")
        target = _first(it, "trgetNm", "지원대상", "target", "신청자격", "지원기업")
        content = _first(it, "지원내용", "bsnsSumryCn", "사업개요", "지원한도", "content", "지원유형")
        url = _first(it, "pblancUrl", "공고문(URL)", "rceptEngnHmpgUrl", "url", "URL", "detailUrl")
        field = _first(it, "pldirSportRealmLclasCodeNm", "대분류", "지원분야", "업종별 제한사항", "category")
        region_f = _first(it, "지역별 지원 가능 여부", "지역별지원가능여부", "region", "area")
        posted = _first(it, "creatPnttm", "데이터기준일", "regDt", "등록일", "posted")

        start, end = parse_period(period)
        blob = " ".join([title, field, target, content])
        amin, amax = guess_age(blob)
        pid = re.sub(r"\s+", "", title)[:40] + "_" + (start or "")

        if url and url.startswith("/"):
            url = "https://www.bizinfo.go.kr" + url

        out.append({
            "id": pid,
            "title": title,
            "org": org or "정부·공공기관",
            "cat": guess_cat(blob),
            "region": guess_region(region_f + " " + title),
            "ageMin": amin, "ageMax": amax,
            "gender": guess_gender(blob),
            "target": (target or "제한 없음")[:120],
            "amount": (re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", content or "")).strip() or "공고문 참조")[:600],
            "start": start, "end": end,
            "impact": 3,
            "posted": _norm_date(posted),
            "url": url or "https://www.bizinfo.go.kr",
        })
    # 중복 제거(같은 id는 하나로)
    seen, uniq = set(), []
    for o in out:
        if o["id"] in seen:
            continue
        seen.add(o["id"])
        uniq.append(o)
    return uniq


def _norm_date(s):
    m = re.search(r"(\d{4})[.\-/]?(\d{2})[.\-/]?(\d{2})", s or "")
    return f"{m.group(1)}-{m.group(2)}-{m.group(3)}" if m else TODAY.isoformat()


def load_prev():
    try:
        with open(OUT, encoding="utf-8") as f:
            return {x["id"]: x for x in json.load(f).get("items", [])}
    except Exception:
        return {}


def main():
    if not API_KEY:
        print("[error] DJ_API_KEY 환경변수가 없습니다. 공공데이터포털 인증키를 넣어주세요.")
        raise SystemExit(1)

    prev = load_prev()
    raw = fetch_all()
    items = normalize(raw)
    print(f"[info] 수집 {len(raw)}건 → 정규화 {len(items)}건")

    if not items:
        print("[warn] 수집 결과 0건 — 기존 데이터를 유지하고 종료합니다.")
        return

    fresh = kept = closed = 0
    out_items = []
    for it in items:
        # 마감 지난 건 제외
        if it["end"]:
            try:
                if datetime.date.fromisoformat(it["end"]) < TODAY:
                    closed += 1
                    continue
            except Exception:
                pass
        old = prev.get(it["id"])
        it["isNew"] = old is None
        if old is None:
            fresh += 1
        else:
            kept += 1
            it["posted"] = old.get("posted", it["posted"])  # 최초 등록일 유지
        out_items.append(it)

    # 최신순 정렬
    out_items.sort(key=lambda x: x.get("posted", ""), reverse=True)

    payload = {
        "updated": datetime.datetime.now().isoformat(timespec="seconds"),
        "count": len(out_items),
        "items": out_items,
    }
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=1)

    print(f"[done] 저장 {len(out_items)}건 (신규 {fresh} · 유지 {kept} · 마감제외 {closed}) → {OUT}")


if __name__ == "__main__":
    main()
