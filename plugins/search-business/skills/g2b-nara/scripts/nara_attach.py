"""나라장터 공고 첨부 — 목록·다운로드 링크·파일 받기. 공고번호만 있으면 된다.

    python <스킬폴더>/scripts/nara_attach.py --notice R26BK01865282 --list
    python <스킬폴더>/scripts/nara_attach.py --notice R26BK01865282 --links
    python <스킬폴더>/scripts/nara_attach.py --notice R26BK01865282 --only 과업지시서 --out-dir ./g2b-nara-out
    python <스킬폴더>/scripts/nara_attach.py --notice R26BK01865282 R26BK01644114 --out-dir ./g2b-nara-out

- --list 는 파일을 만들지 않고 표(문서구분·파일명·크기, 합계)를 낸다. --links 는 파일마다 다운로드 URL.
  URL 은 로그인·쿠키 없이 브라우저에서 바로 받힌다.
- 다운로드는 --out-dir(기본 ./g2b-nara-out) 밑 `<공고번호>_<공고명>/` 폴더에 원본 파일명으로 받고,
  받은 목록을 `<out-dir>/_받은목록.md` 에 덧붙인다. 크기·파일 형식이 목록과 다르면 실패로 남긴다.
- 부분 실패(종료코드 3) 뒤에는 같은 명령에 --skip-existing 을 붙여 실패분만 다시 받는다.
Exit: 0 성공 / 1 통신·조회 실패 / 2 인자 오류·공고 미발견 / 3 일부 파일 실패
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")

import json
from datetime import datetime

from _nara import render
from _nara.attach import download, notice_files, safe_name
from _nara.errors import TAG, KoreanArgumentParser, describe_error, parse_notice_no, report_error
from _nara.transport import Client


def parse_args(argv: list[str] | None = None):
    p = KoreanArgumentParser(description="나라장터 공고 첨부 목록·링크·다운로드")
    p.add_argument("--notice", nargs="+", required=True, help="공고번호 (여러 개 가능)")
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--list", action="store_true", help="목록만 (파일 안 만듦)")
    mode.add_argument("--links", action="store_true", help="파일마다 다운로드 URL")
    p.add_argument("--only", nargs="+", help="파일명·문서구분에 이 글자가 든 것만")
    p.add_argument("--out-dir", dest="out_dir", default="./g2b-nara-out", help="받을 폴더 (기본 ./g2b-nara-out)")
    p.add_argument("--skip-existing", action="store_true", help="같은 이름·크기로 이미 받은 파일은 건너뜀")
    return p.parse_args(argv)


def _pick(files, only):
    if not only:
        return files
    return [f for f in files if any(o in f["파일명"] or o in f["문서구분"] for o in only)]


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        targets = [parse_notice_no(n) for n in args.notice]
    except ValueError as exc:
        print(f"{TAG} {exc}", file=sys.stderr)
        return 2
    client = Client()
    code, report, md = 0, [], []
    for no, ord_ in targets:
        key = f"{no}-{ord_}"
        try:
            title, files = notice_files(client, no, ord_)
        except LookupError as exc:
            print(f"{TAG} {exc}", file=sys.stderr)
            code = max(code, 2)
            continue
        except Exception as exc:
            report.append({"공고번호": key, "실패": report_error(f"첨부 목록 실패({key})", exc)})
            code = max(code, 1)
            continue
        files = _pick(files, args.only)
        total = sum(f["크기"] or 0 for f in files)
        head = f"{key} {title} — 첨부 {len(files)}개, 합계 {total:,}B"
        if args.list or args.links:
            md.append(f"### {render.esc(head)}\n")
            if args.links:
                md.extend(f"- [{render.esc(f['파일명'])}]({f['다운로드']})" for f in files)
                md.append("")
            else:
                md.append(render.table(["순번", "문서구분", "파일명", "크기"],
                                        [[str(f["순번"]), render.esc(f["문서구분"]), render.esc(f["파일명"]), render.won(f["크기"])]
                                         for f in files], {0, 3}))
            report.append({"공고번호": key, "공고명": title, "첨부": files})
            continue
        folder = Path(args.out_dir) / safe_name(f"{key}_{title}", 80)
        rows = []
        for f in files:
            try:
                rows.append(download(client, f, folder, skip_existing=args.skip_existing))
            except Exception as exc:
                info = describe_error(exc)
                rows.append({"파일": f["파일명"], "크기": f["크기"], "상태": "실패", **info})
        failed = [r for r in rows if r["상태"] == "실패"]
        if failed:
            code = max(code, 3)
        report.append({"공고번호": key, "공고명": title, "폴더": str(folder.resolve()), "파일": rows})
        lines = [f"### {render.esc(key + '_' + title)}\n",
                 *( [f"{len(rows)}개 중 {len(failed)}개 실패\n"] if failed else []),
                 render.table(["파일", "크기", "상태"],
                               [[render.esc(r["파일"]), render.won(r["크기"]),
                                 r["상태"] + (f" ({r['종류']})" if r["상태"] == "실패" else "")] for r in rows], {1})]
        md.append("\n".join(lines))
    if args.list or args.links:
        render.write_output("\n".join(md) + "\n", None)
        return code
    if md:
        manifest = Path(args.out_dir) / "_받은목록.md"
        manifest.parent.mkdir(parents=True, exist_ok=True)
        with manifest.open("a", encoding="utf-8") as fh:
            fh.write(f"\n## {datetime.now():%Y-%m-%d %H:%M}\n\n" + "\n".join(md) + "\n")
        print(f"{TAG} 다운로드 결과: {render.md_file_link(manifest.name, manifest)}", file=sys.stderr)
    print(json.dumps(report, ensure_ascii=False, indent=1))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
