# 나라장터 API — 동작 조건과 다시 찾는 방법

도구가 403·422·응답 형식 오류로 깨졌을 때, 고치는 사람이 읽는 문서다. 사용 규칙은 SKILL.md.

## 목차
- 동작 조건
- endpoints.json
- 사이트가 바뀌었을 때
- 대체 다운로드 경로(RAONK)
- 공식 OpenAPI

## 동작 조건

나라장터(www.g2b.go.kr)는 WebSquare 화면이고, 화면은 내부 JSON API 를 부른다(2026-12 실측).

- `POST <경로>.do`, 본문 `{"<데이터맵>": {...}}`, `Content-Type: application/json`
- **세션 쿠키** — 메인(`GET /`) 한 번으로 받는다(SSO 를 거쳐 돌아옴). 없으면 403 `ErrorCode -801`
- **`menu-info` 헤더** — 그 API 를 부르는 **화면**의 값(`menuNo`·`menuCangVal`·`bsneClsfCd`·`scrnNo`). 다른 화면 값이면 같은 403
- User-Agent·Referer·submissionid 는 검사하지 않는다
- 목록 API 기간 상한 1년(넘으면 422 `검색 가능 기간은 최대 1년 입니다.`), 통합검색 5년
- 페이지: 공고목록은 `startIndex`/`endIndex`(한 페이지 1,000까지, 5,000은 응답이 끊김), 나머지는 `currentPage`. 응답의 `nextRowYn` 은 늘 `N` — 쓰지 않는다
- 첨부 다운로드는 `GET /pn/pnp/pnpe/UntyAtchFile/downloadFile.do?bidPbancNo&bidPbancOrd&fileType=&fileSeq=<첨부순번>&prcmBsneSeCd=` — 쿠키 불필요

## endpoints.json

`scripts/_nara/endpoints.json` 한 파일에 API 마다 경로(`path`)·화면(`screen` → `screens` 의 menu-info)·데이터맵(`datamap`)·
화면이 보내는 기본 본문(`body`)이 있다. 목록 API 는 페이지 방식(`paging`)·응답 배열 키(`list_key`)·날짜/키워드/업무구분 필드 이름도 갖는다.
코드는 바뀐 값만 덮어써 보낸다(`transport.Client.call`). **사이트가 바뀌면 대부분 이 파일만 고친다.**

## 사이트가 바뀌었을 때

1. 증상을 나눈다 — 모든 API 403: 세션·헤더 규칙이 바뀜 / 한 API 만 403: 그 화면의 menu-info 가 바뀜 /
   404: 경로가 바뀜 / 200 인데 빈 결과·키 없음: 데이터맵이나 응답 키가 바뀜.
2. 메뉴 정보: 메인 HTML 안에 전체 메뉴 JSON(`menuNo`·`menuCangVal`·`scrnSrcePathNm`·`prmsLgnLvelCnt`)이 들어 있다. `prmsLgnLvelCnt` 1 이면 로그인 없이 쓰는 화면.
3. 실제 요청을 잡는다 — 화면 XML 은 직접 받을 수 없어(404 안내 페이지) 브라우저로 잡는 편이 빠르다.
   Playwright(설치된 Chrome)로 메인을 열고 `com.gfnOpenMenu('<menuCangVal>')` 로 화면을 띄운 뒤 검색·클릭하며
   `page.on('response')` 로 `.do` 요청의 URL·`menu-info` 헤더·본문을 기록한다. 공고 상세는 바로가기 URL 을 열면 바로 잡힌다.
   - 화면의 기간 입력은 조작이 까다롭다. `page.route` 로 요청 본문의 날짜만 바꿔 보내면 된다.
   - 팝업 공지가 클릭을 가리면 `.w2popup_window`·`.w2modal` 요소를 지운다.
4. 잡은 값으로 `endpoints.json` 을 고치고, 브라우저 없이 같은 요청이 되는지 확인한 뒤 헤더를 하나씩 빼 보며 필수 조건을 다시 적는다.
5. 오프라인 테스트 견본(`tests/fixtures/g2b/`)도 새 응답으로 바꾼다. 개인 이름·전화 필드는 가짜 값으로 바꾼다(공개 저장소).

## 대체 다운로드 경로(RAONK)

화면의 다운로드 버튼은 RAON K 업로더로 `POST /fs/fsc/fsca/fileUpload.do` 에 `k01=<암호문>` 을 보낸다(쿠키 불필요).
- 평문은 `kc\x0c<명령>\x0b<키>\x0c<값>...`. c10(`k31` 원본파일명·`k21` `<첨부그룹>,<순번>`) → 응답에 서버 경로와 크기, c11(`k26` 서버 경로 등) → 파일 바이트
- 암호: AES-128-CBC·PKCS7, 키=IV=업로더 설정 `keyValue` 앞 15자 + 0x00(응답은 앞 14자 + 0x00 0x00), base64 알파벳 치환
  `hituvabcdejklmnopqrxyzsfgwBCDEANOPQRSFGHIJKLYZMTUVWX5890167234+/=`. `keyValue` 는 화면 `KUPLOADTOP.G_CURRKUPLOADER._config.security` 에 있다
- 첨부그룹은 공고 상세 `dmItemMap.itemPbancUntyAtchFileNo`
위 GET URL 이 막혔을 때만 이 경로로 구현한다(암호 패키지 의존이 생긴다).

## 공식 OpenAPI

조달데이터허브(https://data.g2b.go.kr/, 실제 호출은 `apis.data.go.kr/1230000/...`)의 입찰공고·낙찰·계약 서비스. data.go.kr 키가 필요하고
2026-11 부터 검색 기간이 7일이다. 지명업체 명단·대금지급·일괄 연기는 없다. 공고 상세·최종낙찰자·첨부 URL 은 있어 웹 API 가 깨졌을 때 값 확인용으로 쓸 수 있다.
