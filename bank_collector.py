"""
다자금 은행/사업자 대출 실데이터 수집기
- 서민금융진흥원_소상공인(서민) 대출상품 취급기관 정보 API (공공데이터포털 B553701)
- 이 API는 XML만 반환하고, 실제 필드는 idNo/insttNm/corpNo/fninstAdr/prdNm/prdDesc 이다.
- 상품(prdNm)별로 취급기관(insttNm)을 모아 banks.json 으로 저장한다.

환경변수:
  DJ_API_KEY       : 공공데이터포털 인증키 (정책자금과 같은 키)
  DJ_BANK_API_URL  : (선택) 다른 엔드포인트 쓸 때만 — 비어 있으면 기본값 사용
"""

import os
import re
import json
import time
import datetime
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

API_KEY = (os.environ.get("DJ_API_KEY") or "").strip()
# 빈 문자열이 기본값을 덮지 않도록 'or' 로 처리 (시크릿 미등록 시 "" 방지)
API_URL = (os.environ.get("DJ_BANK_API_URL") or "").strip() or \
    "http://apis.data.go.kr/B553701/LoanProductHandlingAgencyInfoService"
OP_CANDIDATES = ["", "/getLoanProductHandlingAgencyInfo", "/getLoanProductList",
                 "/getList", "/getProductList"]
OUT = os.environ.get("DJ_BANK_OUT", "banks.json")

BANK_COLORS = {
    "햇살론": "#f59e0b", "미소금융": "#0f9d58", "성실상환": "#2f6bff",
    "근로자": "#6a4cff", "소상공인": "#e8870b", "창업": "#0a84c1",
    "자영업": "#e8870b", "전환": "#108a73", "새희망": "#d6336c",
}


def _req(url):
    r = urllib.request.Request(url, headers={"User-Agent": "dajageum/1.0"})
    with urllib.request.urlopen(r, timeout=40) as resp:
        return resp.read().decode("utf-8", "replace")


def _call_raw(base, page, rows):
    q = {
        "serviceKey": API_KEY, "ServiceKey": API_KEY,
        "numOfRows": rows, "pageNo": page,
    }
    url = base + ("&" if "?" in base else "?") + urllib.parse.urlencode(q)
    return _req(url)


def _parse_items(raw):
    """JSON 먼저, 안 되면 XML 로 item 목록을 뽑는다."""
    raw = (raw or "").strip()
    if not raw:
        return []
    if raw[:1] in "[{":
        try:
            data = json.loads(raw)
            for path in (("items", "item"), ("response", "body", "items", "item"),
                         ("items",), ("item",), ("data",)):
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
            if isinstance(data, list):
                return data
        except Exception:
            pass
    # XML 파싱
    try:
        root = ET.fromstring(raw)
        items = []
        for it in root.iter("item"):
            d = {}
            for ch in list(it):
                d[ch.tag] = (ch.text or "").strip()
            if d:
                items.append(d)
        return items
    except Exception as e:
        print("[warn] XML 파싱 실패:", e, "| 앞부분:", raw[:160])
        return []


def _find_base():
    for op in OP_CANDIDATES:
        base = API_URL.rstrip("/") + op
        try:
            if _parse_items(_call_raw(base, 1, 10)):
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
    # 이 API는 페이지 쪼개면 중복이 생기므로 한 번에 크게 받는다.
    try:
        rows = _parse_items(_call_raw(base, 1, 2000))
        print(f"[info] 단일 호출 수집: {len(rows)}건")
        return rows
    except Exception as e:
        print(f"[warn] 단일 호출 실패, 페이지 방식 시도: {e}")
    out, page = [], 1
    while page <= 20:
        batch = _parse_items(_call_raw(base, page, 100))
        if not batch:
            break
        out.extend(batch)
        if len(batch) < 100:
            break
        page += 1
        time.sleep(0.3)
    return out


def color_for(name):
    for k, c in BANK_COLORS.items():
        if k in name:
            return c
    return "#2f6bff"


def pick_amount(desc):
    """설명문에서 금액만 조심스럽게 추출 (% 는 신용평점일 수 있어 제외)."""
    s = re.sub(r"\s+", " ", desc or "")
    m = re.search(r"(?:최대|최고|한도)?\s*[\d][\d,]*\s*(?:억\s*원|억|천만\s*원|백만\s*원|만\s*원)", s)
    return m.group(0).strip() if m else "취급기관 문의"


def normalize(rows):
    products = {}
    for it in rows:
        if not isinstance(it, dict):
            continue
        pname = (it.get("prdNm") or it.get("상품명") or "").strip()
        org = (it.get("insttNm") or it.get("기관명") or "").strip()
        desc = (it.get("prdDesc") or it.get("상품설명") or "").strip()
        if not pname:
            continue
        p = products.setdefault(pname, {
            "product": pname, "orgs": set(), "desc": desc,
            "color": color_for(pname),
        })
        if org:
            p["orgs"].add(org)
        if desc and len(desc) > len(p["desc"]):
            p["desc"] = desc

    out = []
    for p in products.values():
        orgs = sorted(o for o in p["orgs"] if o)
        lead = orgs[0] if orgs else "서민금융진흥원"
        more = f" 외 {len(orgs)-1}곳" if len(orgs) > 1 else ""
        out.append({
            "bank": lead + more,
            "product": p["product"],
            "rate": "취급기관 문의",
            "limit": pick_amount(p["desc"]) if re.search(r"(최대|최고|한도)[^가-힣]{0,6}[\d]", p["desc"]) else "취급기관 문의",
            "target": "소상공인·서민·개인사업자",
            "feature": f"취급기관 {len(orgs)}곳" if orgs else "정책서민금융",
            "color": p["color"],
            "desc": re.sub(r"\s+", " ", p["desc"])[:200],
            "url": "https://www.kinfa.or.kr",
        })
    out.sort(key=lambda x: (-int(x["feature"].replace("취급기관 ", "").replace("곳", "") or 0)
                            if x["feature"].startswith("취급기관") else 0, x["product"]))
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
        "source": "서민금융진흥원_서민대출상품 취급기관 정보 (공공데이터포털)",
        "items": items,
    }
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=1)
    print(f"[done] 저장 {len(items)}종 → {OUT}")


if __name__ == "__main__":
    main()
