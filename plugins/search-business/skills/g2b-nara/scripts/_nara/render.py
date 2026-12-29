"""출력 — 마크다운 표·파일 이름·파일 링크·저장.

파일 링크 규칙은 ebid 에서 실측으로 정한 것을 그대로 쓴다(ebid `_ebid/normalize.py` 의 `md_file_link` 독스트링):
절대경로, `<>` 로 감싸지 않음, 공백 `%20`·괄호 `%28 %29`, 라벨의 `[ ] _ |` 이스케이프.
"""
from __future__ import annotations

import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

from .errors import TAG


def esc(text: Any) -> str:
    s = "" if text is None else str(text)
    return s.replace("|", "\\|").replace("[", "\\[").replace("]", "\\]").replace("_", "\\_").replace("\n", " ")


def won(value: Any) -> str:
    return f"{value:,}" if isinstance(value, int) else ""


def pct(value: Any) -> str:
    return f"{value:.3f}" if isinstance(value, float) else ""


def link(text: Any, url: str) -> str:
    return f"[{esc(text)}]({url})" if url else esc(text)


def file_url(path: Any) -> str:
    text = str(Path(path).resolve()).replace("\\", "/")
    return "file:" + text if text.startswith("//") else "file:///" + text.lstrip("/")


def md_file_link(label: Any, path: Any) -> str:
    url = file_url(path).replace("(", "%28").replace(")", "%29").replace(" ", "%20")
    return f"[{esc(label)}]({url})"


def result_filename(kind: str, keyword: str | None, suffix: str, stamp: str) -> str:
    """`nara_<종류>_<키워드>_<YYYYMMDD-HHMM>.<확장자>` — 괄호를 쓰지 않는다."""
    clean = re.sub(r"[^\w가-힣.-]+", "_", str(keyword or "").strip()).strip("_") or "전체"
    return f"nara_{kind}_{clean}_{stamp}.{suffix}"


def stamp_now() -> str:
    return f"{datetime.now():%Y%m%d-%H%M}"


def write_output(text: str, out_path: str | Path | None, link_label: str = "링크") -> None:
    """경로가 있으면 저장하고 stderr 에 완성된 링크를 찍는다(stdout 은 비운다). 없으면 stdout."""
    if out_path:
        p = Path(out_path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
        print(f"{TAG} {link_label}: {md_file_link(p.name, p)}", file=sys.stderr)
    else:
        sys.stdout.write(text)


def table(head: list[str], rows: list[list[str]], right: set[int] = frozenset()) -> str:
    sep = ["---:" if i in right else "---" for i in range(len(head))]
    lines = ["| " + " | ".join(head) + " |", "| " + " | ".join(sep) + " |"]
    lines += ["| " + " | ".join(r) + " |" for r in rows]
    return "\n".join(lines) + "\n"


STAGE_TABLES = {
    "공고": (["공고번호", "공고명", "업무구분", "수요기관", "추정가격", "게시일시", "입찰마감", "공고종류"], {4},
            lambda r: [r["공고번호"], link(r["공고명"], r["바로가기"]), r["업무구분"], esc(r["수요기관"]),
                       won(r["추정가격"]), r["게시일시"], r["입찰마감"], r["공고종류"]]),
    "개찰": (["공고번호", "공고명", "수요기관", "개찰일시", "참가", "1순위", "투찰금액", "투찰률", "진행"], {4, 6, 7},
            lambda r: [r["공고번호"], link(r["공고명"], r["바로가기"]), esc(r["수요기관"]), r["개찰일시"],
                       str(r["참가수"] or ""), esc(r["1순위"]), won(r["1순위투찰금액"]), pct(r["투찰률"]), r["진행"]]),
    "낙찰": (["공고번호", "공고명", "수요기관", "개찰일시", "참가", "낙찰자", "낙찰금액", "투찰률", "추정가격"], {4, 6, 7, 8},
            lambda r: [r["공고번호"], link(r["공고명"], r["바로가기"]), esc(r["수요기관"]), r["개찰일시"],
                       str(r["참가수"] or ""), esc(r["낙찰자"]), won(r["낙찰금액"]), pct(r["투찰률"]), won(r["추정가격"])]),
    "연기": (["공고번호", "공고명", "공고기관", "변경개찰일시", "연기처리일시"], set(),
            lambda r: [r["공고번호"], link(r["공고명"], r["바로가기"]), esc(r["공고기관"]), r["변경개찰일시"], r["연기처리일시"]]),
    "통합": (["구분", "번호", "사업명", "일자", "수요기관", "계약방법", "계약금액"], {6},
            lambda r: [r["구분"], r["번호"], link(r["사업명"], r["바로가기"]), r["일자"], esc(r["수요기관"]),
                       esc(r["계약방법"]), won(r["계약금액"])]),
}


def stage_markdown(stage: str, rows: list[dict[str, Any]], *, keyword: str, period: str, truncated: bool) -> str:
    head, right, fn = STAGE_TABLES[stage]
    title = f"### [{stage}] '{keyword or '전체'}' 검색 결과 ({period}, {len(rows)}건)\n\n"
    if truncated:
        title += f"> 건수 상한에 닿아 {len(rows)}건에서 잘렸습니다. 기간을 좁히거나 --limit 을 올리세요.\n\n"
    if not rows:
        return title + "결과 없음\n"
    return title + table(head, [fn(r) for r in rows], right)


def notice_markdown(n: dict[str, Any], *, top: int = 20) -> str:
    out = [f"### {esc(n.get('공고명') or n['공고번호'])}\n", f"공고번호 {n['공고번호']} · [나라장터에서 보기]({n['바로가기']})\n"]
    if n.get("안내"):
        return "\n".join(out + [n["안내"], ""])
    keys = ["업무구분", "공고종류", "공고상태", "참조번호", "공고기관", "수요기관", "계약방법", "입찰방식", "낙찰방법",
            "낙찰하한율", "계약구분", "배정예산", "기초금액", "추정가격", "게시일시", "입찰서제출", "개찰일시", "진행"]
    rows = [[k, won(n[k]) if isinstance(n.get(k), int) else esc(n.get(k))] for k in keys if n.get(k) not in (None, "")]
    out.append(table(["항목", "값"], rows))
    if n.get("지명업체"):
        out.append(f"\n**지명업체 {len(n['지명업체'])}곳**\n")
        out.append(table(["업체명", "사업자번호", "대표자"], [[esc(e["업체명"]), e["사업자번호"], esc(e["대표자"])] for e in n["지명업체"]]))
    award = n.get("최종낙찰")
    if award:
        out.append(f"\n**최종낙찰** {esc(award['낙찰자'])} ({award['사업자번호']}) · {won(award['낙찰금액'])}원 · "
                   f"투찰률 {pct(award['투찰률'])}% · 참가 {award['참가수']}곳\n")
    rank = n.get("개찰순위") or []
    if rank:
        shown = rank[:top]
        out.append(f"\n**개찰 순위** ({len(rank)}곳{f', 상위 {top}곳만 표시' if len(rank) > top else ''})\n")
        out.append(table(["순위", "업체명", "사업자번호", "투찰금액", "투찰률", "비고"],
                          [[str(r["순위"] or ""), esc(r["업체명"]), r["사업자번호"], won(r["투찰금액"]), pct(r["투찰률"]), esc(r["비고"])]
                           for r in shown], {0, 3, 4}))
    files = n.get("첨부") or []
    if files:
        out.append(f"\n**첨부 {len(files)}개**\n")
        out.append(table(["문서구분", "파일명", "크기"], [[esc(f["문서구분"]), link(f["파일명"], f["다운로드"]), won(f["크기"])] for f in files], {2}))
    for f in n.get("부분실패") or []:
        out.append(f"\n> {f['항목']} 조회 실패 [{f['종류']}] {esc(f['메시지'])}\n")
    return "\n".join(out) + "\n"
