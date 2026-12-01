"""나라장터 공고 한 건 — 공고번호로 상세·지명업체·개찰 순위·최종낙찰자·첨부 목록을 한 번에.

    python <스킬폴더>/scripts/nara_notice.py --notice R26BK01644114
    python <스킬폴더>/scripts/nara_notice.py --notice R26BK01644114-000 R25BK01209657 --json
    python <스킬폴더>/scripts/nara_notice.py --notice R26BK01644114 --out-dir <폴더>

- 업무구분(공사·기술용역·물품·일반용역)은 스크립트가 판별한다. 민간·기타 위탁 공고는 나라장터에 상세가 없어 바로가기만.
- 기본 출력은 마크다운(대화창에 그대로 붙임). --json 은 원본 구조, --out-dir 은 md·json 저장 + 링크.
- 첨부는 목록과 다운로드 URL 까지. 파일로 받으려면 nara_attach.py.
Exit: 0 성공 / 1 통신·응답 실패 / 2 인자 오류·공고 미발견 / 3 일부 항목 실패(나머지는 출력)
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")

import json

from _nara import render
from _nara.errors import TAG, KoreanArgumentParser, parse_notice_no, report_error
from _nara.notice import lookup
from _nara.transport import Client


def parse_args(argv: list[str] | None = None):
    p = KoreanArgumentParser(description="나라장터 공고 한 건 조회 (상세·지명업체·개찰 순위·최종낙찰자·첨부)")
    p.add_argument("--notice", nargs="+", required=True, help="공고번호 (예 R26BK01644114 또는 R26BK01644114-000)")
    p.add_argument("--json", action="store_true", help="마크다운 대신 JSON")
    p.add_argument("--no-files", action="store_true", help="첨부 목록을 조회하지 않음")
    p.add_argument("--top", type=int, default=20, help="마크다운에 보일 개찰 순위 수 (기본 20, JSON 은 전체)")
    p.add_argument("--out-dir", dest="out_dir", help="md·json 을 이 폴더에 저장")
    return p.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        targets = [parse_notice_no(n) for n in args.notice]
    except ValueError as exc:
        print(f"{TAG} {exc}", file=sys.stderr)
        return 2
    client = Client()
    results, code = [], 0
    for no, ord_ in targets:
        try:
            results.append(lookup(client, no, ord_, with_files=not args.no_files))
        except LookupError as exc:
            print(f"{TAG} {exc}", file=sys.stderr)
            code = max(code, 2)
        except Exception as exc:
            info = report_error(f"조회 실패({no}-{ord_})", exc)
            results.append({"공고번호": f"{no}-{ord_}", "실패": info})
            code = max(code, 1)
    if any(r.get("부분실패") for r in results) and code == 0:
        code = 3
    md = "\n".join(render.notice_markdown(r, top=args.top) for r in results if "실패" not in r)
    data = json.dumps(results, ensure_ascii=False, indent=1) + "\n"
    if args.out_dir:
        stamp = render.stamp_now()
        key = targets[0][0] + (f"_외{len(targets) - 1}건" if len(targets) > 1 else "")
        render.write_output(md, Path(args.out_dir) / render.result_filename("공고상세", key, "md", stamp), "공고 상세")
        render.write_output(data, Path(args.out_dir) / render.result_filename("공고상세_data", key, "json", stamp), "원본 데이터")
    else:
        render.write_output(data if args.json else md, None)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
