"""나라장터 검색 — 공고·개찰·최종낙찰·연기공고·통합검색을 공고명 키워드와 기간으로 찾는다.

    python <스킬폴더>/scripts/nara_search.py --keyword "국도 ITS" --md --out-dir <폴더>
    python <스킬폴더>/scripts/nara_search.py --keyword "실시설계" --stage 낙찰 --from 20240101 --md --out-dir <폴더>
    python <스킬폴더>/scripts/nara_search.py --keyword "CCTV" --type 공사 물품 --md --out-dir <폴더>
    python <스킬폴더>/scripts/nara_search.py --keyword "원주청 국도 ITS" --stage 통합 --kind 계약 --md --out-dir <폴더>
    python <스킬폴더>/scripts/nara_search.py --from 20261124 --stage 연기 --md --out-dir <폴더>

- 단계(--stage): 공고(기본) · 개찰(1순위·참가수) · 낙찰(최종낙찰자, 키워드가 있으면 추정가격·배정예산도 붙임) ·
  연기(일괄 연기공고) · 통합(발주계획~대금지급 전 단계, --kind 로 한 단계만).
- 업무구분(--type)은 기본 전체이며 한 번 호출로 함께 가져온다.
- 기간 미지정 시 최근 1년(통합은 5년). 목록 API 의 1년 상한은 스크립트가 구간을 나눠 처리한다.
- --keyword 없이 검색하려면 --from 필수(통합은 키워드 필수). --limit(기본 5000)에 닿으면 잘림을 알린다.
- --out-dir 을 주면 md(--md 일 때)와 원본 JSON 을 저장하고 stdout 에는 건수 한 줄만, 링크는 stderr.
Exit: 0 성공 / 1 통신·응답 실패 / 2 인자·날짜 오류
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # 어느 작업 폴더에서도 _nara 를 찾는다
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")

import json

from _nara import render
from _nara.errors import DATE_HINT, TAG, KoreanArgumentParser, report_error
from _nara.normalize import CODES
from _nara.search import ALL_TYPES, STAGES, search
from _nara.transport import Client
from _nara.window import label, resolve_period


def parse_args(argv: list[str] | None = None):
    p = KoreanArgumentParser(description="나라장터 공고·개찰·낙찰·연기·통합 검색 (웹 API, 키 불필요)")
    p.add_argument("--keyword", default="", help="공고명(통합은 사업명)에 포함될 검색어")
    p.add_argument("--stage", default="공고", choices=list(STAGES), help="검색 단계 (기본 공고)")
    p.add_argument("--type", dest="types", nargs="+", choices=ALL_TYPES, help="업무구분 (기본 전체)")
    p.add_argument("--kind", choices=list(CODES["통합검색구분"]), default="전체", help="통합 검색의 단계 (기본 전체)")
    p.add_argument("--from", dest="date_from", help="시작일 YYYYMMDD (게시일 기준, 생략 시 최근 1년·통합 5년)")
    p.add_argument("--to", dest="date_to", help="종료일 YYYYMMDD (생략 시 오늘)")
    p.add_argument("--limit", type=int, default=5000, help="최대 건수 (기본 5000)")
    p.add_argument("--md", action="store_true", help="JSON 대신 마크다운 표")
    p.add_argument("--out-dir", dest="out_dir", help="이 폴더에 저장하고 파일명은 스크립트가 짓는다")
    return p.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.stage == "통합" and not args.keyword:
        print(f"{TAG} 통합 검색은 --keyword 가 필요합니다", file=sys.stderr)
        return 2
    if not args.keyword and not args.date_from:
        print(f"{TAG} --keyword 없이 검색하려면 --from 이 필수입니다 (기간 내 전체를 가져오므로). 예: --from 20261124",
              file=sys.stderr)
        return 2
    try:
        start, end = resolve_period(args.date_from, args.date_to,
                                    lookback_days=1826 if args.stage == "통합" else 365)
    except ValueError as exc:
        print(f"{TAG} {exc if '이후' in str(exc) else DATE_HINT + f' (입력 오류: {exc})'}", file=sys.stderr)
        return 2
    period = label(start, end)
    try:
        rows, truncated = search(Client(), args.stage, keyword=args.keyword, start=start, end=end,
                                 types=args.types, kind=args.kind if args.stage == "통합" else "", limit=args.limit)
    except Exception as exc:
        report_error("검색 실패", exc)
        return 1

    cond = {"단계": args.stage, "키워드": args.keyword, "기간": period, "업무구분": args.types or "전체",
            **({"통합구분": args.kind} if args.stage == "통합" else {})}
    payload = {"출처": "나라장터", "검색": cond, "건수": len(rows), "잘림": truncated, "항목": rows}
    md = render.stage_markdown(args.stage, rows, keyword=args.keyword, period=period, truncated=truncated)
    count_line = f"[{args.stage}] '{args.keyword or '전체'}' {len(rows)}건 ({period}){' — 잘림' if truncated else ''}"
    if args.out_dir:
        stamp = render.stamp_now()
        out = Path(args.out_dir)
        if args.md:
            render.write_output(md, out / render.result_filename(args.stage, args.keyword, "md", stamp), "결과 목록")
        render.write_output(json.dumps(payload, ensure_ascii=False, indent=1) + "\n",
                            out / render.result_filename(f"{args.stage}_data", args.keyword, "json", stamp), "원본 데이터")
        print(count_line)
    else:
        render.write_output(md if args.md else json.dumps(payload, ensure_ascii=False, indent=1) + "\n", None)
    if truncated:
        print(f"{TAG} --limit {args.limit} 에서 잘렸습니다. 기간을 좁히거나 --limit 을 올리세요", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
