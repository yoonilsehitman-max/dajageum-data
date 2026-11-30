# 다자금 자동 갱신 서버 (dajageum-data)

전국 정책자금을 **매일 자동으로 긁어와** `dajageum.json` 한 파일로 만들어 두는 엔진입니다.
한 번 세팅하면 **GitHub가 하루 4번(6시간마다) 알아서 실행**합니다. 서버비 0원.

---

## 처음 한 번만: 세팅 3단계 (약 10분)

### 1단계 — 공공데이터포털 인증키 발급 (무료)
1. https://www.data.go.kr 접속 → 회원가입/로그인
2. 검색창에 **"기업마당 지원사업"** 검색 → 해당 데이터(오픈API) 클릭
3. **[활용신청]** 버튼 클릭 → 사용목적 간단히 적고 신청 (대부분 **즉시 자동승인**)
4. 마이페이지 → **"오픈API" → "인증키"** 에서 **일반 인증키(Decoding)** 복사
   - 이 값이 아래 `DJ_API_KEY` 입니다.
   - 활용신청한 데이터 상세페이지의 **"요청주소(엔드포인트)"** 도 복사해두면 좋아요 → `DJ_API_URL`

### 2단계 — 이 폴더를 GitHub에 올리기
1. GitHub에서 새 저장소 생성: 이름 **dajageum-data** (Public)
2. 이 폴더(collector.py, dajageum.json, .github/…)를 통째로 업로드/푸시

### 3단계 — 인증키를 비밀값으로 등록
저장소 → **Settings → Secrets and variables → Actions → New repository secret**
- 이름 `DJ_API_KEY`, 값 = 1단계에서 복사한 인증키  ← **필수**
- (선택) 이름 `DJ_API_URL`, 값 = 요청주소(엔드포인트)  ← 기본값과 다를 때만

끝! 이제 **Actions 탭 → "다자금 자동 갱신" → Run workflow** 로 한 번 돌려보면
`dajageum.json`이 실데이터로 갱신됩니다. 이후엔 6시간마다 자동 실행돼요.

---

## 앱이랑 연결하기
앱(index.html) 상단의 `const DATA_URL = '';` 에 아래 주소를 넣으면 끝:
```
https://raw.githubusercontent.com/yoonilsehitman-max/dajageum-data/main/dajageum.json
```
→ 앱이 열릴 때마다 최신 `dajageum.json`을 받아 보여줍니다. (주소가 비어있으면 내장 샘플로 동작)

---

## 작동 방식 (안 궁금하면 안 봐도 됨)
- `collector.py` 가 기업마당 API를 **끝까지 페이지 수집** → 지역·나이·성별·업종·카테고리 **태그로 정규화**
- 직전 `dajageum.json` 과 **비교(diff)**: 새 공고 `isNew`, **접수마감 지난 건 자동 제외**, 최초 등록일 유지
- 결과를 `dajageum.json` 으로 저장 → 바뀐 게 있으면 GitHub Actions가 자동 커밋

## 갱신 주기 바꾸기
`.github/workflows/refresh.yml` 의 `cron: "0 */6 * * *"` 숫자만 바꾸면 됩니다.
(예: `"0 */3 * * *"` = 3시간마다, `"0 0 * * *"` = 하루 1번)
