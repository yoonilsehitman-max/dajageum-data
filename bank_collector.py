"""
다자금 은행/사업자 대출 실데이터 수집기
- 서민금융진흥원_소상공인 대출상품 취급기관 정보 API (공공데이터포털 B553701)
- 상품명·취급기관 등을 모아 banks.json 으로 저장 (앱 '은행 대출' 탭이 이 파일을 받음)

환경변수:
  DJ_API_KEY       : 공공데이터포털 인증키 (정책자금과 같은 키 사용 가능)
  DJ_BANK_API_URL  : (선택) 다른 엔드포인트 쓸 때만
"""

import os
import re
import json
import time
import datetime
import urllib.parse
import urllib.request

API_KEY = os.environ.get("DJ_API_KEY", "").strip()
API_URL = os.environ.get(
    "DJ_BANK_API_URL",
    "http://apis.data.go.kr/B553701/LoanProductHandlingAgencyInfoService",
).strip()
OP_CANDIDATES = ["", "/getLoanProductHandlingAgencyInfo", "/getLoanProductList",
                 "/getList", "/getProductList"]
OUT = os.environ.get("DJ_BANK_OUT", "banks.json")

# 상품명 키워드 → 색상/아이콘 (앱 표시용)
BANK_COLORS = {
    "햇살론": "#f59e0b", "미소금융": "#0f9d58", "성실상환": "#2f6bff",
    "근로자": "#6a4cff", "소상공인": "#e8870b", "창업": "#0a84c1",
}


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
        "serviceKey": API_KEY, "ServiceKey": API_KEY,
        "returnType": "json", "dataType": "json", "type": "json", "_type": "json",
        "numOfRows": per, "pageNo": page,
    }
    url = base + ("&" if "?" in base else "?") + urllib.parse.urlencode(q)
    return json.loads(_req(url))


def _extract(data):
    if isinstance(data, list):
        return data
    for path in (("items",), ("item",), ("response", "body", "items", "item"),
                 ("response", "body", "items"), ("data",), ("result",)):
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


def _find_base():
    for op in OP_CANDIDATES:
        base = API_URL.rstrip("/") + op
        try:
            if _extract(_call(base, 1, 10)):
                print(f"[info] 사용 엔드포인트: {base}")
                return base
        except Exception as e:
            print(f"[warn] 후보 실패 {base}: {e}")
    return None


def fetch_all():
    base = _find_base()
    if not base:
        print("[error] 대출상품을 반환하는 엔드포인트를 찾지 못했습니다.")
        return []
    rows, page, per = [], 1, 100
    while page <= 50:
        try:
            batch = _extract(_call(base, page, per))
        except Exception as e:
            print(f"[warn] page {page} 실패: {e}")
            break
        if not batch:
            break
        rows.extend(batch)
        print(f"[info] page {page}: +{len(batch)} (누적 {len(rows)})")
        if len(batch) < per:
            break
        page += 1
        time.sleep(0.4)
    return rows


def color_for(name):
    for k, c in BANK_COLORS.items():
        if k in name:
            return c
    return "#2f6bff"


def normalize(rows):
    products = {}
    for it in rows:
        if not isinstance(it, dict):
            continue
        pname = _first(it, "prdNm", "상품명", "productName", "loanPrdNm", "fncPrdNm")
        org = _first(it, "orgNm", "기관명", "취급기관", "fncInstNm", "instNm",
                     "금융기관명", "handleInstNm")
        rate = _first(it, "intRate", "금리", "이자율", "loanRate")
        limit = _first(it, "loanLmt", "대출한도", "한도", "limit")
        target = _first(it, "trgt", "대상", "지원대상", "loanTrgt")
        addr = _first(it, "orgAddr", "금융기관 주소", "주소", "address")
        if not pname:
            continue
        p = products.setdefault(pname, {
            "product": pname, "orgs": set(), "rate": rate or "취급기관 문의",
            "limit": limit or "취급기관 문의",
            "target": target or "소상공인·개인사업자",
            "color": color_for(pname),
        })
        if org:
            p["orgs"].add(org)
        if rate and p["rate"] == "취급기관 문의":
            p["rate"] = rate
        if limit and p["limit"] == "취급기관 문의":
            p["limit"] = limit

    out = []
    for p in products.values():
        orgs = sorted(p["orgs"])
        lead = orgs[0] if orgs else "서민금융진흥원"
        more = f" 외 {len(orgs)-1}곳" if len(orgs) > 1 else ""
        out.append({
            "bank": lead + more,
            "product": p["product"],
            "rate": p["rate"],
            "limit": p["limit"],
            "target": p["target"],
            "feature": f"취급기관 {len(orgs)}곳" if orgs else "정책서민금융",
            "color": p["color"],
            "url": "https://www.kinfa.or.kr",
        })
    out.sort(key=lambda x: x["product"])
    return out


def main():
    if not API_KEY:
        print("[error] DJ_API_KEY 환경변수가 없습니다.")
        raise SystemExit(1)
    rows = fetch_all()
    items = normalize(rows)
    print(f"[info] 수집 {len(rows)}건 → 상품 {len(items)}종")
    if not items:
        print("[warn] 0건 — 기존 banks.json 유지하고 종료")
        return
    payload = {
        "updated": datetime.datetime.now().isoformat(timespec="seconds"),
        "count": len(items),
        "source": "서민금융진흥원_소상공인 대출상품 취급기관 정보 (공공데이터포털)",
        "items": items,
    }
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=1)
    print(f"[done] 저장 {len(items)}종 → {OUT}")


if __name__ == "__main__":
    main()
