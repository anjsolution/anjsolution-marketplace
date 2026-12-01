"""검색 기간 — 날짜 해석, 기본 기간, API 상한(목록 1년·통합검색 5년)에 맞춘 분할.

목록 API 는 1년을 넘기면 422 `검색 가능 기간은 최대 1년 입니다.` 를 준다. 사용자가 3년을 물으면
여기서 1년 이하 구간으로 쪼개 순서대로 부르고 결과를 합친다(공고번호로 중복 제거는 호출부).
"""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta

DEFAULT_LOOKBACK_DAYS = 365


def parse_ymd(value: str) -> date:
    text = re.sub(r"[-./]", "", str(value).strip())
    if not re.fullmatch(r"\d{8}", text):
        raise ValueError(f"날짜 형식 오류: {value}")
    try:
        return datetime.strptime(text, "%Y%m%d").date()
    except ValueError:
        raise ValueError(f"없는 날짜: {value}") from None


def resolve_period(date_from: str | None, date_to: str | None, *,
                   lookback_days: int = DEFAULT_LOOKBACK_DAYS, today: date | None = None) -> tuple[date, date]:
    """(--from, --to) → (시작, 끝). 끝 생략은 오늘, 시작 생략은 끝에서 lookback_days 전."""
    end = parse_ymd(date_to) if date_to else (today or date.today())
    start = parse_ymd(date_from) if date_from else end - timedelta(days=lookback_days)
    if start > end:
        raise ValueError(f"--from({start:%Y%m%d})이 --to({end:%Y%m%d})보다 이후입니다")
    return start, end


def split_period(start: date, end: date, max_days: int) -> list[tuple[date, date]]:
    """[start, end] 를 (끝-시작) ≤ max_days-1 일인 구간들로 나눈다. 최신 구간이 먼저 온다."""
    span = timedelta(days=max_days - 1)
    out: list[tuple[date, date]] = []
    hi = end
    while hi >= start:
        lo = max(start, hi - span)
        out.append((lo, hi))
        hi = lo - timedelta(days=1)
    return out


def ymd(d: date) -> str:
    return f"{d:%Y%m%d}"


def label(start: date, end: date) -> str:
    return f"{start:%Y-%m-%d}~{end:%Y-%m-%d}"
