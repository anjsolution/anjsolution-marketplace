"""목록 검색 — 단계(공고·개찰·낙찰·연기·통합)별로 기간 분할·페이지 넘김·중복 제거.

- 업무구분은 코드 여러 개를 공백으로 이어 **한 번에** 보낸다(병렬 호출 불필요). 통합검색은 민간 코드를 받지 않는다.
- 페이지 넘김 방식과 한 페이지 크기는 endpoints.json 의 `paging`. 응답의 `nextRowYn` 은 늘 `N` 이라 쓰지 않는다 —
  받은 행이 페이지 크기보다 적거나 `totCnt` 에 닿으면 멈춘다.
- 페이지 경계에서 1~2건이 겹쳐 오므로 정규화 뒤 키로 중복을 지운다.
"""
from __future__ import annotations

from datetime import date
from typing import Any, Callable

from . import normalize as nz
from .transport import ENDPOINTS, Client
from .window import split_period, ymd

STAGES: dict[str, tuple[str, Callable[[dict[str, Any]], dict[str, Any]], Callable[[dict[str, Any]], Any], str]] = {
    # 단계: (API 이름, 정규화, 중복 키, 정렬 키)
    "공고": ("공고목록", nz.notice_row, lambda r: r["공고번호"], "게시일시"),
    "개찰": ("개찰목록", nz.opening_row, lambda r: (r["공고번호"], r["재입찰"]), "개찰일시"),
    "낙찰": ("낙찰목록", nz.award_row, lambda r: r["공고번호"], "개찰일시"),
    "연기": ("연기목록", nz.postpone_row, lambda r: (r["공고번호"], r["연기번호"]), "변경개찰일시"),
    "통합": ("통합검색", nz.unified_row, lambda r: (r["구분"], r["번호"]), "일자"),
}
ALL_TYPES = list(nz.CODES["업무구분"])


def type_codes(types: list[str] | None, *, unified: bool = False) -> str:
    names = types or ALL_TYPES
    if unified:
        names = [n for n in names if n != "민간"]
    return " ".join(nz.CODES["업무구분"][n]["검색코드"] for n in names)


def fetch_raw(client: Client, name: str, fields: dict[str, Any], start: date, end: date,
              limit: int) -> tuple[list[dict[str, Any]], bool]:
    """기간을 API 상한으로 쪼개고 페이지를 넘기며 원본 행을 모은다. (행, 잘림 여부)."""
    ep = ENDPOINTS[name]
    style, size = ep["paging"]["style"], ep["paging"]["size"]
    k_from, k_to = ep["date_keys"]
    rows: list[dict[str, Any]] = []
    for lo, hi in split_period(start, end, ep.get("max_days") or 100000):
        page = 1
        while True:
            f = dict(fields, **{k_from: ymd(lo), k_to: ymd(hi)})
            if style == "index":
                f.update(startIndex=(page - 1) * size + 1, endIndex=page * size, recordCountPerPage=str(size))
            else:
                f.update(currentPage=page, recordCountPerPage=str(size))
            got = client.call(name, f).get(ep["list_key"]) or []
            rows.extend(got)
            if len(rows) >= limit:
                return rows[:limit], True
            total = got[0].get("totCnt") if got else None
            if len(got) < size or (total and page * size >= int(total)):
                break
            page += 1
    return rows, False


def search(client: Client, stage: str, *, keyword: str, start: date, end: date,
           types: list[str] | None = None, kind: str = "", limit: int = 5000) -> tuple[list[dict[str, Any]], bool]:
    """단계 하나를 검색해 정규화·중복 제거·최신순 정렬한 행과 잘림 여부를 돌려준다."""
    name, norm, key, sort_key = STAGES[stage]
    ep = ENDPOINTS[name]
    fields: dict[str, Any] = {k: keyword for k in ep["keyword_keys"]}
    if ep.get("type_key"):
        fields[ep["type_key"]] = type_codes(types, unified=(stage == "통합"))
    if stage == "통합":
        fields["untySrchSeCd"] = nz.CODES["통합검색구분"].get(kind or "전체", "")
    raw, truncated = fetch_raw(client, name, fields, start, end, limit)
    seen: dict[Any, dict[str, Any]] = {}
    for item in raw:
        row = norm(item)
        seen.setdefault(key(row), row)
    rows = sorted(seen.values(), key=lambda r: r.get(sort_key) or "", reverse=True)
    if stage == "낙찰" and keyword and rows:
        _fill_prices(client, rows, keyword=keyword, start=start, end=end, types=types, limit=limit)
    return rows, truncated


def _fill_prices(client: Client, rows: list[dict[str, Any]], **kw: Any) -> None:
    """낙찰 행에 추정가격·배정예산을 붙인다 — 연도별 비교에 필요하다. 같은 조건의 공고 검색 한 번."""
    notices, _ = search(client, "공고", **kw)
    by_no = {n["공고번호"]: n for n in notices}
    for r in rows:
        n = by_no.get(r["공고번호"])
        if n:
            r["추정가격"], r["배정예산"] = n["추정가격"], n["배정예산"]
