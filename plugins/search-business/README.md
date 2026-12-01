# search-business

공공 발주 공고를 **찾고 → 체결된 계약을 확인하고 → 어떻게 됐는지 보고 → 첨부를 받아 읽는** 플러그인입니다.
한국도로공사 전자조달(ebid.ex.co.kr)과 조달청 나라장터(www.g2b.go.kr)를 지원합니다. 둘 다 로그인·API 키 없이 동작합니다.

## 설치

```
/plugin install search-business@anjsolution        # Claude Code
codex plugin add search-business@anjsolution        # Codex
```

Python 3.10+ 와 `pip install -r requirements.txt` (requests) 가 필요합니다.
hwp/hwpx/pdf 첨부를 읽으려면 문서 스킬(kordoc 등)을 함께 설치하세요.

### Codex 는 네트워크 허용 설정이 필수입니다

Codex 샌드박스(`workspace-write`)는 **기본값이 외부 네트워크 차단**이라, 설정 없이는 ebid·나라장터 호출이
전부 실패합니다. `~/.codex/config.toml` 에 다음을 넣으세요.

```toml
[sandbox_workspace_write]
network_access = true
```

일회성으로 실행할 때는 `codex -c 'sandbox_workspace_write.network_access=true'`.

같은 샌드박스가 **쓰기도 워크스페이스(와 `/tmp`) 안으로 제한**합니다. 그래서 이 플러그인은 결과
파일을 항상 **현재 작업 폴더 밑 `ebid-out/`·`g2b-nara-out/`** 에 만들고 절대경로·임시폴더는 쓰지 않습니다.
`.gitignore` 에 두 폴더를 넣어두면 깔끔합니다. (기본값은 *저장하지 않음* 이라,
파일은 결과가 많거나 직접 요청했을 때만 생깁니다.)

## 할 수 있는 것

| 질문 | 도구 |
|---|---|
| "VMS 1년치 공고 검색해줘" | `ebid_search_common.py --keyword VMS` |
| "터널 관련 계약된 거 (수의계약 포함)" | `ebid_search_contract.py --keyword 터널` |
| "누가 담당이고 업체 대표는 누구야, 왜 수의로 됐어" | `ebid_search_contract.py --keyword 터널 --detail` |
| "202602664 누가 낙찰됐어?" | `ebid_result.py --notice 202602664` |
| "첨부 목록 보여줘 / 단가산출서만 받아줘" | `ebid_fetch.py --notice … --list` / `--only 단가 --out <폴더>` |
| "나라장터에서 국도 ITS 공고 찾아줘" | `nara_search.py --keyword "국도 ITS"` |
| "실시설계용역 연도별 낙찰가 비교" | `nara_search.py --keyword … --stage 낙찰 --from 20230101` |
| "이 공고 지명업체랑 개찰 순위" | `nara_notice.py --notice R26BK01644114` |
| "이 공고 첨부 받아줘 / 다운로드 링크 줘" | `nara_attach.py --notice … --out-dir <폴더>` / `--links` |

설치 후에는 평소처럼 질문하면 도로공사는 `ebid`, 나라장터·조달청은 `g2b-nara` 스킬이 알아서 도구를 씁니다.

## 구조

```
agents/
└── issue-tracker.md         실패 시 이슈 조회·기록 (스킬 공용)
skills/ebid/
├── SKILL.md                 규칙 (검색·응답·첨부 판독)
├── scripts/                 공개 CLI 4개(공고 검색·계약 검색·개찰·첨부) + _ebid/ 내부 패키지 (codes.json 에 코드 매핑)
└── references/              필드 사전 · 문서 판독 지침 · 소스 접근성
skills/g2b-nara/
├── SKILL.md                 규칙 (도구 선택·검색·출력·실패 대응)
├── scripts/                 공개 CLI 3개(검색·공고 한 건·첨부) + _nara/ 내부 패키지 (endpoints.json 에 API 표)
└── references/              필드 사전 · API 동작 조건과 재조사 절차
```

## 문제가 생기면

| 증상 | 원인·해결 |
|---|---|
| Codex 에서 `ProxyError … 127.0.0.1:9` 로 검색 실패, 웹 검색으로 대체됨 | Codex 샌드박스가 외부 네트워크를 막은 것. `codex -c 'sandbox_workspace_write.network_access=true'` 로 실행하거나 `~/.codex/config.toml` 에 같은 설정을 둔다 |
| `ebid.ex.co.kr 에 연결하지 못했습니다 … [network]` | 네트워크·프록시·샌드박스 차단. 위 Codex 행 참고 |
| `ModuleNotFoundError: requests` | `pip install -r requirements.txt` |
| 딥링크를 열었는데 목록 화면만 뜸 | URL 이 중간에 잘린 것. 결과 JSON 의 `딥링크` 값을 통째로 복사 |
| 계약 건 링크가 없음 | 계약공개현황 화면은 URL 파라미터를 읽지 않아 건별 링크가 원래 없음. `default.do?menuId=NPRO20001` 에서 계약명으로 조회 |
| `--detail` 이 느림 | 건당 요청 1회. 기본 30건 상한 — 기간을 좁히거나 `--detail-limit` 조정 |
| 나라장터 검색이 `--limit` 에서 잘림 | 키워드 없이 넓은 기간을 검색한 것(1주 6,000건 이상). 기간을 좁히거나 `--limit` 을 올린다 |
| 나라장터 `HTTP 403 … 접근 권한이 존재하지 않습니다` | 사이트 화면 구성이 바뀐 것. 아래 이슈 절차가 돈다. 고치는 방법은 `skills/g2b-nara/references/nara-API-재조사.md` |

### 실패하면 알려진 해결부터 찾고, 새로 찾은 것은 이슈로 남깁니다

웹 화면용 API 를 쓰는 도구라 사이트가 바뀌면 깨질 수 있습니다. 사이트나 도구 쪽 문제로 실패하면(네트워크·입력 문제는 제외)
`issue-tracker` 에이전트가 이 저장소의 이슈에서 같은 증상과 해결 방법을 찾고(로그인 불필요), 고쳐진 버전이 있으면 업데이트를 안내하고,
알려진 우회가 있으면 그대로 해 봅니다. 실패와 우회 결과는 이슈나 댓글로 남기고 주소를 한 줄로 알려 줍니다(GitHub 로그인 필요, `gh auth login`).
저장소가 공개라 이슈에는 검색어·로컬 경로·계정을 넣지 않습니다.

## 소스 한계

자동 검색은 ebid 와 나라장터. EIASS·관보·뉴스와 나라장터 공식 OpenAPI 는 `skills/ebid/references/소스-접근성.md` 참고.

## 검증

`tests/` 에 오프라인 테스트(`python -m pytest tests/`). 온라인 스모크는 공고 202506507(검색) /
202602664(개찰) / 202602663(첨부), 계약은 `--keyword 장미원 --from 20260801 --detail` 로 확인합니다.
나라장터는 `nara_search.py --keyword "원주청 국도 ITS 구축사업 실시설계" --stage 낙찰 --from 20240101`(3건) /
`nara_notice.py --notice R26BK01644114`(지명 4곳·순위 4곳·첨부 4개) / `nara_attach.py --notice R26BK01865282 --list`(첨부 4개).

## 문의

Ai-Ops · khchoi@anjsol.co.kr
