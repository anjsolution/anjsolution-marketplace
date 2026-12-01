"""공고 한 건 — 공고번호만으로 업무구분을 판별하고 상세·지명업체·개찰 순위·최종낙찰자·첨부 목록을 모은다.

- 업무구분 판별(`공고판별`)의 prcmBsneSeCd 로 상세 API 를 고른다(codes.json 업무구분.상세).
  상세 요청 본문은 셋 다 같다. 민간·기타는 나라장터 상세가 없어 판별 결과와 바로가기만 낸다.
- 개찰 순위는 상세의 진행 목록(`dlBidBasePgstL`)에서 개찰이 끝난 차수만 조회한다.
- 최종낙찰자는 낙찰 목록 API 에 공고번호를 넣어 거른다(기간 없이 된다).
"""
from __future__ import annotations

from typing import Any

from . import normalize as nz
from .errors import G2bError, describe_error
from .transport import Client


def detail_api_of(type_code: str) -> str | None:
    for info in nz.CODES["업무구분"].values():
        if str(type_code) in info["업무코드"]:
            return info["상세"]
    return None


def classify(client: Client, no: str, ord_: str) -> dict[str, Any]:
    res = client.call("공고판별", {"bidPbancNo": no, "bidPbancOrd": ord_}).get("result") or {}
    if not res.get("bidPbancCnt"):
        raise LookupError(f"공고를 찾지 못했습니다: {no}-{ord_}")
    return res


def fetch_detail(client: Client, no: str, ord_: str, type_code: str) -> dict[str, Any] | None:
    api = detail_api_of(type_code)
    if not api:
        return None
    data = client.call(api, {"bidPbancNo": no, "bidPbancOrd": ord_})
    if not data.get("dmItemMap"):
        raise G2bError(f"{api}: 상세 응답에 dmItemMap 이 없음")
    return data


def fetch_ranking(client: Client, no: str, ord_: str, type_code: str,
                  progress: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for p in progress:
        if "개찰" not in (p.get("bidPgstNm") or "") or "완료" not in (p.get("bidPgstNm") or ""):
            continue
        res = client.call("개찰상세", {"bidPbancNo": no, "bidPbancOrd": ord_, "prcmBsneSeCd": type_code,
                                    "bidClsfNo": p.get("bidClsfNo") or "0",
                                    "bidPrgrsOrd": p.get("bidPrgrsOrd") or "000"}).get("result") or {}
        out.extend(nz.ranking(res))
    return out


def fetch_award(client: Client, no: str, ord_: str) -> dict[str, Any] | None:
    rows = client.call("낙찰목록", {"bidPbancNo": no, "bidPbancOrd": ord_, "prcmBsneSeCd": "",
                                 "fromBidDt": "", "toBidDt": ""}).get("result") or []
    for r in rows:
        row = nz.award_row(r)
        if row["공고번호"] == f"{no}-{ord_}":
            return {k: row[k] for k in ("낙찰자", "사업자번호", "낙찰금액", "투찰률", "참가수")}
    return None


def fetch_attachments(client: Client, group: str | None, no: str, ord_: str) -> list[dict[str, Any]]:
    if not group:
        return []
    files = client.call("첨부목록", {"untyAtchFileNo": group}).get("dlUntyAtchFileL") or []
    files.sort(key=lambda x: x.get("scrnIndtOdr") or 0)
    return [nz.attachment(f, no, ord_) for f in files]


def lookup(client: Client, no: str, ord_: str, *, with_files: bool = True) -> dict[str, Any]:
    """공고 한 건의 전부. 실패한 부분은 `부분실패` 에 남기고 나머지는 채운다."""
    cls = classify(client, no, ord_)
    type_code = str(cls.get("prcmBsneSeCd") or "")
    detail = fetch_detail(client, no, ord_, type_code)
    if detail is None:
        return {"공고번호": f"{no}-{ord_}", "업무구분": nz.type_name_of(type_code),
                "안내": "나라장터에 상세가 없는 공고(민간·기타 위탁)입니다. 바로가기에서 연계 화면을 확인하세요.",
                "바로가기": nz.links.notice_url(no, ord_)}
    out = nz.notice_detail(detail, no, ord_, type_code)
    progress = detail.get("dlBidBasePgstL") or []
    out["진행"] = " / ".join(sorted({p.get("bidPgstNm") or "" for p in progress} - {""})) or "개찰 전"
    failures: list[dict[str, Any]] = []
    steps = [("개찰순위", lambda: fetch_ranking(client, no, ord_, type_code, progress)),
             ("최종낙찰", lambda: fetch_award(client, no, ord_))]
    if with_files:
        group = (detail.get("dmItemMap") or {}).get("itemPbancUntyAtchFileNo")
        steps.append(("첨부", lambda: fetch_attachments(client, group, no, ord_)))
    for label, fn in steps:
        try:
            out[label] = fn()
        except Exception as exc:  # 한 부분이 깨져도 나머지는 낸다
            out[label] = None
            failures.append({"항목": label, **describe_error(exc)})
    if failures:
        out["부분실패"] = failures
    return out
