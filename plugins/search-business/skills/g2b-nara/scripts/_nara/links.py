"""공고 바로가기·첨부 다운로드 URL.

- 바로가기: `/link/PNPE027_01/single/` 에 공고번호·차수 — 로그인 없이 공고 상세가 뜬다. 업무구분은 사이트가 판별한다.
- 다운로드: `downloadFile.do` 에 공고번호·차수·첨부순번 — 쿠키·키 없이 GET 으로 받힌다.
  `prcmBsneSeCd` 는 비워 둔다(틀린 값이면 422, 파라미터를 빼면 404 안내 페이지).
  첨부순번은 1부터라는 보장이 없어 반드시 첨부 목록의 `atchFileSqno` 를 쓴다.
"""
from __future__ import annotations

from urllib.parse import urlencode

BASE_URL = "https://www.g2b.go.kr"


def notice_url(no: str, ord_: str = "000") -> str:
    return f"{BASE_URL}/link/PNPE027_01/single/?" + urlencode({"bidPbancNo": no, "bidPbancOrd": ord_})


def download_url(no: str, ord_: str, file_seq: int | str) -> str:
    query = urlencode({"bidPbancNo": no, "bidPbancOrd": ord_, "fileType": "", "fileSeq": file_seq,
                       "prcmBsneSeCd": ""})
    return f"{BASE_URL}/pn/pnp/pnpe/UntyAtchFile/downloadFile.do?{query}"
