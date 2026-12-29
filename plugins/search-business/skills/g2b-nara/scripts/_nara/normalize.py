"""응답 정규화 — 원본 필드를 한글 키로. 필드 의미는 references/nara-필드사전.md.

나라장터 응답 문자열에는 HTML 엔티티(`&#40;`·`&lt;br/&gt;`)와 통합검색의 `<b>` 강조가 섞여 온다 → `clean`.
원본 필드는 넘기지 않는다(행마다 수십~수백 개라 결과 파일이 커진다). 필요한 값이 생기면 여기에 키를 더한다.
"""
from __future__ import annotations

import html
import json
import re
from pathlib import Path
from typing import Any

from . import links

CODES = json.loads(Path(__file__).with_name("codes.json").read_text(encoding="utf-8"))


def clean(value: Any) -> str:
    if value is None:
        return ""
    text = html.unescape(html.unescape(str(value)))
    text = re.sub(r"<br\s*/?>", " ", text, flags=re.I)
    text = re.sub(r"<[^>]+>", "", text)
    return re.sub(r"\s+", " ", text).strip()


def amount(value: Any) -> int | None:
    if value in (None, ""):
        return None
    try:
        return int(float(str(value).replace(",", "").strip()))
    except ValueError:
        return None


def ratio(value: Any) -> float | None:
    try:
        return float(str(value).strip()) if value not in (None, "") else None
    except ValueError:
        return None


def biz_no(value: Any) -> str:
    text = re.sub(r"\D", "", str(value or ""))
    return f"{text[:3]}-{text[3:5]}-{text[5:]}" if len(text) == 10 else text


def dt(value: Any) -> str:
    """'2026/07/29 11:00:00' · '20260729' · '2026-07-29 11:00' → '2026-07-29 11:00'."""
    text = clean(value)
    if re.fullmatch(r"\d{8}", text):
        return f"{text[:4]}-{text[4:6]}-{text[6:]}"
    text = text.replace("/", "-")
    m = re.match(r"(\d{4}-\d{2}-\d{2})(?:[ T](\d{2}:\d{2}))?", text)
    return " ".join(p for p in m.groups() if p) if m else text


def split_no(no_ord: str) -> tuple[str, str]:
    no, _, ord_ = str(no_ord).partition("-")
    return no, ord_ or "000"


def type_name_of(code: Any) -> str:
    for name, info in CODES["업무구분"].items():
        if str(code) in info["업무코드"]:
            return name
    return str(code or "")


# ── 목록 행 ───────────────────────────────────────────────────────────────
def notice_row(x: dict[str, Any]) -> dict[str, Any]:
    no, ord_ = x.get("bidPbancUntyNo") or "", x.get("bidPbancUntyOrd") or "000"
    posted = clean(x.get("pbancPstgDt"))                       # '2026/12/01 09:14 (2026/12/08 10:00)'
    m = re.search(r"\((.+?)\)", posted)
    stage = " > ".join(p for p in (x.get("gupBsneUntNm"), x.get("stepBsneUntNm"), x.get("prssBsneUntNm")) if p)
    return {
        "공고번호": f"{no}-{ord_}", "공고명": clean(x.get("bidPbancNm")),
        "업무구분": x.get("prcmBsneSeCdNm") or "", "공고종류": x.get("pbancSttsNm") or "",
        "발주기관": clean(x.get("oderInstUntyGrpNm")), "수요기관": clean(x.get("dmstNm")),
        "게시일시": dt(posted.split("(")[0]), "입찰마감": dt(m.group(1)) if m else "",
        "낙찰방법": clean(x.get("scsbdMthdNm")), "추정가격": amount(x.get("prspPrce")),
        "배정예산": amount(x.get("alotBgtAmt")),
        "진행단계": f"{stage} ({x.get('bsnePrssPrgrsSeNm')})" if stage and x.get("bsnePrssPrgrsSeNm") else stage,
        "바로가기": links.notice_url(no, ord_),
    }


def opening_row(x: dict[str, Any]) -> dict[str, Any]:
    no, ord_ = split_no(x.get("bidPbancNoOrd") or "")
    return {
        "공고번호": f"{no}-{ord_}", "재입찰": x.get("reBidNo") or "000", "공고명": clean(x.get("bidPbancNm")),
        "업무구분": x.get("prcmBsneSeCdNm") or "", "수요기관": clean(x.get("dmstUntyGrpNm")),
        "개찰일시": dt(x.get("onbsPrnmntDt")), "참가수": amount(x.get("bidPrcpCnt")),
        "1순위": clean(x.get("supplierNm")), "1순위투찰금액": amount(x.get("bidAmt")),
        "투찰률": ratio(x.get("biddingRatio")), "진행": x.get("bidPgstNm") or "",
        "바로가기": links.notice_url(no, ord_),
    }


def award_row(x: dict[str, Any]) -> dict[str, Any]:
    no, ord_ = split_no(x.get("bidPbancNoOrd") or "")
    return {
        "공고번호": f"{no}-{ord_}", "공고명": clean(x.get("bidPbancNm")), "업무구분": x.get("prcmBsneSeCdNm") or "",
        "수요기관": clean(x.get("dmstUntyGrpNm")), "개찰일시": dt(x.get("onbsPrnmntDt")),
        "참가수": amount(x.get("bidPrcpCnt")), "낙찰자": clean(x.get("supplierNm")),
        "사업자번호": biz_no(x.get("etpsBzmnRegNo")), "낙찰금액": amount(x.get("bidAmt")),
        "투찰률": ratio(x.get("biddingRatio")), "추정가격": None, "배정예산": None,
        "바로가기": links.notice_url(no, ord_),
    }


def postpone_row(x: dict[str, Any]) -> dict[str, Any]:
    no, ord_ = split_no(x.get("bidPbancNoOrd") or "")
    return {
        "공고번호": f"{no}-{ord_}", "공고명": clean(x.get("bidPbancNm")), "공고기관": clean(x.get("pbancInstUntyGrpNm")),
        "변경개찰일시": dt(x.get("afcgOnbsDt")), "연기처리일시": dt(x.get("pspmPrcsCmptnDt")),
        "연기번호": x.get("pbancPspmNo") or "", "바로가기": links.notice_url(no, ord_),
    }


def unified_row(x: dict[str, Any]) -> dict[str, Any]:
    no, ord_ = x.get("bizNo") or "", x.get("bizOrd") or ""
    kind = x.get("untySrchSeNm") or ""
    is_bid = kind in ("입찰공고", "개찰결과")
    return {
        "구분": kind, "번호": f"{no}-{ord_}" if ord_ else no, "사업명": clean(x.get("bizNm")),
        "일자": dt(x.get("bizYmd")), "공고기관": clean(x.get("pbancInstUntyGrpNm")),
        "수요기관": clean(x.get("dmstUntyGrpNm")), "업무구분": clean(x.get("prcmBsneAreaNm")),
        "계약방법": clean(x.get("bidCtrtMthdNm")), "계약금액": amount(x.get("ctrtAmt")),
        "바로가기": links.notice_url(no, ord_ or "000") if is_bid else "",
    }


# ── 공고 한 건 ─────────────────────────────────────────────────────────────
def notice_detail(detail: dict[str, Any], no: str, ord_: str, type_code: str) -> dict[str, Any]:
    m = detail.get("dmItemMap") or {}
    base = detail.get("dmItemList4") or detail.get("dmItemBaseAmtList") or []
    start, end = dt(m.get("slprRcptBgngDt")), dt(m.get("slprRcptDdlnDt"))
    out = {
        "공고번호": f"{no}-{ord_}", "공고명": clean(m.get("bidPbancNm")),
        "업무구분": clean(m.get("prcmBsneSeNm")) or type_name_of(type_code),
        "공고종류": clean(m.get("pbancKndNm")), "공고상태": clean(m.get("pbancSttsNm")),
        "참조번호": clean(m.get("usrDocNoVal")),
        "공고기관": clean(m.get("pbancInstUntyGrpNm")), "수요기관": clean(m.get("dmstUntyGrpNm")),
        "계약방법": clean(m.get("stdCtrtMthdNm") or m.get("bidCtrtMthdNm")),
        "입찰방식": clean(m.get("bidMthdNm")), "낙찰방법": clean(m.get("scsbdMthdNm")),
        "낙찰하한율": ratio(m.get("scsbdLwlmRat")), "계약구분": clean(m.get("ctrtTyNm")),
        "배정예산": amount(m.get("alotBgtAmt")), "추정가격": amount(m.get("prspPrce")),
        "부가세": amount(m.get("vatAmt")), "기초금액": amount(base[0].get("baseAmt")) if base else None,
        "게시일시": dt(m.get("pbancPstgDt")), "입찰서제출": f"{start} ~ {end}" if start or end else "",
        "개찰일시": dt(m.get("onbsPrnmntDt")),
        "지역제한": clean(m.get("rgnLmtYnNm")), "업종제한": clean(m.get("lcnsLmtYnNm")),
        "담당부서": clean(m.get("pbancPicDeptNm")),
        "바로가기": links.notice_url(no, ord_),
    }
    out["지명업체"] = [{"업체명": clean(e.get("etpsUntyGrpNm")), "사업자번호": biz_no(e.get("bzmnRegNo")),
                     "대표자": clean(e.get("rprsvNm"))} for e in detail.get("dmEtpsGrpList") or []]
    return out


def ranking(result: dict[str, Any]) -> list[dict[str, Any]]:
    return [{"순위": amount(x.get("onbsRnkg")), "업체명": clean(x.get("grpNm")),
             "사업자번호": biz_no(x.get("bzmnRegNo")), "대표자": clean(x.get("rprsvNm")),
             "투찰금액": amount(x.get("bdngAmt")), "투찰률": ratio(x.get("bdrt")),
             "투찰일시": dt(x.get("slprRcptnDt")), "비고": clean(x.get("bidUfnsRsn"))}
            for x in result.get("successBidInfo") or []]


def attachment(x: dict[str, Any], no: str, ord_: str) -> dict[str, Any]:
    kind = x.get("atchFileKndCd") or ""
    return {"순번": x.get("atchFileSqno"), "문서구분": CODES.get("첨부종류", {}).get(kind, kind),
            "파일명": clean(x.get("orgnlAtchFileNm")), "크기": amount(x.get("fileSz")),
            "다운로드": links.download_url(no, ord_, x.get("atchFileSqno"))}
