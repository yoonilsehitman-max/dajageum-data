# 다자금 — 앱인토스(.ait) 빌드 브랜치

`toss-build` 브랜치는 토스 앱인토스용 `다자금` 미니앱 번들을 빌드하기 위한 브랜치예요.
`main` 브랜치의 데이터 수집(`dajageum.json`, `banks.json`, `collector.py` 등)은 이 브랜치와 무관하며 건드리지 않습니다.

## 구성

- `index.html` — 다자금 웹 앱 (정책자금 1,290건, 은행 대출 탭 제외)
- `src/toss-ads.ts` — `@apps-in-toss/web-framework` 3.x 공식 광고 API 연동
  - 배너: `TossAds.initialize` → `TossAds.attachBanner('ait.v2.live.07a27776dfd74719', '#toss-banner-slot')`
  - 전면형: `loadFullScreenAd` → `showFullScreenAd` (`ait.v2.live.3b9f212afa4d4cfd`, 공고 상세 3회마다 · 최소 90초 간격)
- `apps-in-toss.config.ts` — `appName: dajageum`, `webBundleDir: dist`
- `.github/workflows/build-ait.yml` — push 시 `.ait` 빌드 후 artifact 업로드

## 빌드

```bash
npm install
npm run build      # vite build && ait build → dajageum.ait
```

만들어진 `dajageum.ait`를 앱인토스 콘솔(워크스페이스 110211 / `dajageum`)의 "앱 번들"에 업로드합니다.
