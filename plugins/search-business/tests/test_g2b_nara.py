"""g2b-nara 오프라인 테스트 — 네트워크 없이 API 표·정규화·기간 분할·페이지 넘김·첨부 검증·CLI 인자를 본다.

견본(tests/fixtures/g2b)은 2026-12 실제 응답을 잘라 둔 것이다. 개인 이름·전화 필드는 가짜 값으로 바꿨다.
"""
import json
import subprocess
import sys
from datetime import date
from pathlib import Path

import pytest

PLUGIN = Path(__file__).resolve().parents[1]
SCRIPTS = PLUGIN / "skills/g2b-nara/scripts"
FIX = Path(__file__).resolve().parent / "fixtures/g2b"
sys.path.insert(0, str(SCRIPTS))

from _nara import links, normalize as nz, render  # noqa: E402
from _nara.attach import check, safe_name  # noqa: E402
from _nara.errors import parse_notice_no  # noqa: E402
from _nara.search import fetch_raw, search, type_codes  # noqa: E402
from _nara.transport import ENDPOINTS, SCREENS  # noqa: E402
from _nara.window import resolve_period, split_period  # noqa: E402


def fixture(name):
    return json.loads((FIX / name).read_text(encoding="utf-8"))


# ── API 표·코드표 ─────────────────────────────────────────────────────────
def test_endpoint_registry_is_complete():
    for name, ep in ENDPOINTS.items():
        assert ep["path"].startswith("/") and ep["path"].endswith(".do"), name
        assert ep["screen"] in SCREENS, name
        assert ep["datamap"] and isinstance(ep["body"], dict), name
        if "paging" in ep:   # 목록 API 는 검색 조건 필드를 모두 가진다
            assert ep["paging"]["style"] in ("index", "page") and ep["paging"]["size"] > 0, name
            assert ep["list_key"] and len(ep["date_keys"]) == 2 and ep["keyword_keys"], name
            for k in ep["date_keys"] + ep["keyword_keys"]:
                assert k in ep["body"], (name, k)


def test_codes_point_to_existing_detail_apis():
    for name, info in nz.CODES["업무구분"].items():
        assert info["검색코드"] and info["업무코드"], name
        assert info["상세"] is None or info["상세"] in ENDPOINTS, name


def test_type_codes_joins_all_by_default_and_unified_drops_private():
    assert type_codes(None).split() == [v["검색코드"] for v in nz.CODES["업무구분"].values()]
    assert "민079999" not in type_codes(None, unified=True)
    assert type_codes(["공사"]) == "조070004"


# ── 기간·번호·링크 ─────────────────────────────────────────────────────────
def test_split_period_respects_one_year_limit():
    parts = split_period(date(2023, 1, 1), date(2026, 12, 1), 365)
    assert parts[0][1] == date(2026, 12, 1) and parts[-1][0] == date(2023, 1, 1)
    for lo, hi in parts:
        assert (hi - lo).days <= 364
    for (lo1, _), (_, hi2) in zip(parts, parts[1:]):   # 빈틈·겹침 없음
        assert (lo1 - hi2).days == 1


def test_resolve_period_defaults_and_errors():
    assert resolve_period(None, "20261201") == (date(2025, 12, 1), date(2026, 12, 1))
    with pytest.raises(ValueError):
        resolve_period("20261301", None)
    with pytest.raises(ValueError):
        resolve_period("20261201", "20261101")


@pytest.mark.parametrize("text,expected", [
    ("R26BK01644114", ("R26BK01644114", "000")),
    ("r26bk01644114-001", ("R26BK01644114", "001")),
    ("20241030257", ("20241030257", "000")),
])
def test_parse_notice_no(text, expected):
    assert parse_notice_no(text) == expected


def test_parse_notice_no_rejects_ebid_style():
    with pytest.raises(ValueError):
        parse_notice_no("202602664")


def test_links():
    assert links.notice_url("R26BK01644114") == \
        "https://www.g2b.go.kr/link/PNPE027_01/single/?bidPbancNo=R26BK01644114&bidPbancOrd=000"
    url = links.download_url("R26BK01865282", "000", 5)
    assert url.endswith("fileSeq=5&prcmBsneSeCd=") and "fileType=&" in url


# ── 정규화 ────────────────────────────────────────────────────────────────
def test_clean_unescapes_entities_and_tags():
    assert nz.clean("문엔지니어링&#40;주&#41;") == "문엔지니어링(주)"
    assert nz.clean("&lt;b&gt;2027년&lt;/b&gt; 원주청") == "2027년 원주청"
    assert nz.biz_no("1168147309") == "116-81-47309"
    assert nz.amount("         445,257,400") == 445257400


def test_list_rows_normalize():
    rows = fixture("list_rows.json")
    n = nz.notice_row(next(r for r in rows["공고목록"] if r["pbancSttsNm"] == "등록공고"))
    assert n["공고번호"] == "R26BK01644114-000" and n["업무구분"] == "기술용역"
    assert n["추정가격"] == 456363637 and n["게시일시"] == "2026-07-22 10:29" and n["입찰마감"] == "2026-07-29 10:00"
    o = nz.opening_row(rows["개찰목록"][0])
    assert o["1순위"] == "문엔지니어링(주)" and o["참가수"] == 4 and o["투찰률"] == 89.334
    a = nz.award_row(rows["낙찰목록"][0])
    assert a["낙찰자"] == "문엔지니어링(주)" and a["사업자번호"] == "116-81-47309" and a["낙찰금액"] == 445257400
    p = nz.postpone_row(rows["연기목록"][0])
    assert p["공고번호"].startswith("R") and p["변경개찰일시"]
    kinds = {nz.unified_row(r)["구분"] for r in rows["통합검색"]}
    assert {"입찰공고", "개찰결과", "계약현황", "대금지급"} <= kinds
    contract = next(nz.unified_row(r) for r in rows["통합검색"] if r["untySrchSeNm"] == "계약현황")
    assert contract["계약금액"] == 445257400 and contract["바로가기"] == ""


def test_notice_detail_ranking_attachments():
    d = nz.notice_detail(fixture("detail_tech_R26BK01644114.json"), "R26BK01644114", "000", "05")
    assert d["계약방법"] == "지명경쟁" and d["기초금액"] == 502000000 and d["낙찰하한율"] == 87.495
    assert [e["업체명"] for e in d["지명업체"]] == ["주식회사 안세기술", "(주)효원엔지니어링", "문엔지니어링(주)", "대영유비텍 주식회사"]
    rank = nz.ranking(fixture("ranking_R26BK01644114.json"))
    assert [r["순위"] for r in rank] == [1, 2, 3, 4] and rank[0]["투찰금액"] == 445257400
    files = [nz.attachment(f, "R26BK01644114", "000") for f in fixture("attachments_R26BK01644114.json")]
    assert {f["문서구분"] for f in files} >= {"공고서(원본)", "과업지시서"}
    assert all(f["다운로드"].startswith("https://www.g2b.go.kr/") for f in files)
    d.update(개찰순위=rank, 최종낙찰=None, 첨부=files, 진행="개찰완료")
    md = render.notice_markdown(d)
    assert "지명업체 4곳" in md and "개찰 순위" in md and "downloadFile.do" in md


# ── 페이지 넘김·중복 제거 (가짜 클라이언트) ─────────────────────────────────
class FakeClient:
    """공고목록 index 방식: 2,500행을 1,000씩 준다. 경계에서 한 행을 겹쳐 보낸다(실측 현상)."""

    def __init__(self, total=2500):
        self.total, self.calls = total, []

    def call(self, name, fields):
        self.calls.append(fields)
        lo, hi = fields["startIndex"], fields["endIndex"]
        lo = max(1, lo - 1) if lo > 1 else lo   # 겹침
        ids = range(lo, min(hi, self.total) + 1)
        return {"result": [{"bidPbancUntyNo": f"R26BK{i:08d}", "bidPbancUntyOrd": "000", "pbancPstgDt": "2026/11/30 09:00",
                            "bidPbancNm": f"공고{i}"} for i in ids]}


def test_fetch_raw_pages_until_short_page():
    c = FakeClient()
    raw, truncated = fetch_raw(c, "공고목록", {}, date(2026, 11, 1), date(2026, 11, 30), limit=10000)
    assert not truncated and len(c.calls) == 3
    assert c.calls[1]["startIndex"] == 1001 and c.calls[1]["endIndex"] == 2000


def test_search_dedupes_overlap_and_truncates():
    rows, truncated = search(FakeClient(), "공고", keyword="x", start=date(2026, 11, 1), end=date(2026, 11, 30))
    assert len(rows) == 2500 and not truncated
    rows, truncated = search(FakeClient(), "공고", keyword="x", start=date(2026, 11, 1), end=date(2026, 11, 30), limit=1500)
    assert truncated and len(rows) <= 1500


# ── 첨부 ──────────────────────────────────────────────────────────────────
def test_attachment_check_and_names():
    f = {"파일명": "공고서.pdf", "크기": 8}
    assert check(b"%PDF-1.7", f) is None
    assert "크기" in check(b"%PDF", f)
    assert "형식" in check(b"<html>xx", f)
    assert check(b"ABCDEFGH", {"파일명": "x.unknown", "크기": 8}) is None
    assert safe_name('a/b:c*?.pdf') == "a_b_c__.pdf"
    assert safe_name("가" * 150 + ".hwpx").endswith(".hwpx") and len(safe_name("가" * 150 + ".hwpx")) <= 100


# ── CLI 인자 (네트워크 없이 끝나는 경로만) ──────────────────────────────────
def run(script, *args, cwd=None):
    return subprocess.run([sys.executable, str(SCRIPTS / script), *args], capture_output=True, text=True,
                          encoding="utf-8", cwd=cwd)


@pytest.mark.parametrize("script,args,needle", [
    ("nara_search.py", [], "--from 이 필수"),
    ("nara_search.py", ["--keyword", "x", "--from", "20261301"], "날짜"),
    ("nara_search.py", ["--stage", "통합", "--from", "20261101"], "통합 검색은 --keyword"),
    ("nara_search.py", ["--keyword", "x", "--stage", "계약"], "지원하지 않습니다"),
    ("nara_notice.py", ["--notice", "202602664"], "공고번호 형식"),
    ("nara_attach.py", ["--notice", "ABC", "--list"], "공고번호 형식"),
])
def test_cli_argument_errors_exit_2(tmp_path, script, args, needle):
    r = run(script, *args, cwd=tmp_path)
    assert r.returncode == 2 and needle in r.stderr, r.stderr


# ── SKILL.md·references 구조 ───────────────────────────────────────────────
SKILL = PLUGIN / "skills/g2b-nara/SKILL.md"


def test_skill_md_structure():
    text = SKILL.read_text(encoding="utf-8")
    fm = text.split("---")[1]
    assert "\nname: g2b-nara\n" in fm
    value = next(l for l in fm.splitlines() if l.startswith("description:")).split(":", 1)[1].strip()
    assert value[0] not in "*&!|>%@`{}[]" and "나라장터" in value
    body = text.split("---", 2)[2]
    assert max(len(l) for l in body.splitlines()) <= 300
    for f in (SKILL.parent / "references").glob("*.md"):
        assert f"references/{f.name}" in text, f.name
    for script in SCRIPTS.glob("nara_*.py"):
        assert script.name in text, script.name


def test_references_have_toc_and_no_personal_data():
    import re
    for f in (SKILL.parent / "references").glob("*.md"):
        lines = f.read_text(encoding="utf-8").splitlines()
        if len(lines) > 60:
            assert any(l.startswith("## 목차") for l in lines[:12]), f.name
        assert not re.search(r"0\d{1,2}-\d{3,4}-\d{4}", "\n".join(lines)), f.name
