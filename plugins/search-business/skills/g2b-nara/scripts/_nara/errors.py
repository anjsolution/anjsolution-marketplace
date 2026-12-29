"""CLI 공통 오류 처리 — 예외를 사용자용 한글 메시지 + 종류 코드로 바꾼다 (ebid 의 것을 옮겨 고침).

종류 코드(`종류`)는 스킬이 분기할 때 쓰는 안정된 값이다:
  network  — 서버에 연결 못 함(프록시·샌드박스 차단·타임아웃·DNS). 사용자 환경 문제
  http     — 서버가 4xx/5xx 응답. 사이트가 바뀌었을 가능성 — 이슈 절차 대상
  server   — 연결은 됐지만 응답 내용이 오류/예상 밖 형식 — 이슈 절차 대상
  file     — 파일명·저장 경로·크기 불일치(첨부)
  unknown  — 그 밖의 예외
결과에 `API`(경로)와 `HTTP`(상태)가 있으면 함께 담는다 — 실패 이슈에 그대로 넘긴다.
"""
from __future__ import annotations

import argparse
import re
import sys
from typing import Any

import requests

TAG = "[g2b-nara]"
NETWORK_HINT = ("www.g2b.go.kr 에 연결하지 못했습니다 — 네트워크·프록시·샌드박스 차단을 확인하세요. "
                "Codex 샌드박스면 network_access=true 가 필요합니다")
DATE_HINT = "날짜는 YYYYMMDD 8자리(예 20260815, 2026-08-15 도 허용)이며 실제 존재하는 날짜여야 합니다"
NOTICE_NO_HINT = ("공고번호는 R26BK01644114 처럼 R·연도 2자리·영문 2자·숫자 8자(2024년 이전은 숫자 11자리)이고, "
                  "차수는 -000 처럼 붙일 수 있습니다")


class G2bError(RuntimeError):
    """사이트가 정상 HTTP 로 오류 응답을 주거나(ErrorCode≠0) 응답 모양이 예상과 다를 때."""

    def __init__(self, message: str, *, api: str | None = None, status: int | None = None):
        super().__init__(message)
        self.api = api
        self.status = status


def _server_message(response: Any) -> str:
    try:
        data = response.json()
        return str(data.get("ErrorMsg") or "").replace("\\n", " ").strip()
    except Exception:
        return ""


def describe_error(exc: BaseException) -> dict[str, Any]:
    """예외 → {"종류", "메시지", ["API"], ["HTTP"]}. 원인 예외명은 메시지 끝에 괄호로 남긴다."""
    name = type(exc).__name__
    if isinstance(exc, requests.exceptions.HTTPError):
        res = exc.response
        status = res.status_code if res is not None else None
        msg = _server_message(res) if res is not None else ""
        info: dict[str, Any] = {"종류": "http",
                                "메시지": f"서버가 HTTP {status} 로 응답했습니다" + (f" — {msg}" if msg else "")}
        if res is not None and res.request is not None:
            info["API"] = requests.utils.urlparse(res.request.url).path
        info["HTTP"] = status
        return info
    if isinstance(exc, (requests.exceptions.ConnectionError, requests.exceptions.Timeout)):
        return {"종류": "network", "메시지": f"{NETWORK_HINT} ({name})"}
    if isinstance(exc, requests.exceptions.RequestException):
        return {"종류": "network", "메시지": f"요청을 보내지 못했습니다 ({name}: {exc})"}
    if isinstance(exc, G2bError):
        info = {"종류": "server", "메시지": f"서버 응답을 해석하지 못했습니다: {exc}"}
        if exc.api:
            info["API"] = exc.api
        if exc.status:
            info["HTTP"] = exc.status
        return info
    if isinstance(exc, (ValueError, OSError)):
        return {"종류": "file", "메시지": str(exc)}
    return {"종류": "unknown", "메시지": f"{name}: {exc}"}


def report_error(prefix: str, exc: BaseException) -> dict[str, Any]:
    """stderr 에 `[g2b-nara] {prefix}: 메시지 [종류] (API …)` 를 찍고 describe 결과를 돌려준다."""
    info = describe_error(exc)
    where = f" (API {info['API']})" if info.get("API") else ""
    print(f"{TAG} {prefix}: {info['메시지']} [{info['종류']}]{where}", file=sys.stderr)
    return info


NOTICE_RE = re.compile(r"^([A-Z]\d{2}[A-Z]{2}\d{8}|\d{11})(?:-(\d{3}))?$")


def parse_notice_no(value: Any) -> tuple[str, str]:
    """'R26BK01644114' / 'R26BK01644114-000' → ('R26BK01644114', '000'). 형식이 틀리면 ValueError.

    차세대(2025-01) 이전 번호(11자리 숫자)도 형식으로는 받지만 웹 API 로 조회되는지는 공고마다 다르다.
    """
    text = str(value or "").strip().upper().replace(" ", "")
    m = NOTICE_RE.match(text)
    if not m:
        raise ValueError(f"공고번호 형식이 아닙니다: {value!r}. {NOTICE_NO_HINT}")
    return m.group(1), m.group(2) or "000"


class KoreanArgumentParser(argparse.ArgumentParser):
    """argparse 의 영어 오류 메시지를 한글로 바꾼다 (종료코드 2 유지)."""

    def error(self, message: str) -> None:  # type: ignore[override]
        m = re.match(r"the following arguments are required: (.+)", message)
        if m:
            text = f"필수 인자가 빠졌습니다: {m.group(1)}"
        else:
            m = re.match(r"argument (\S+): invalid choice: '(.+?)' \(choose from (.+)\)", message)
            if m:
                opt, bad, choices = m.groups()
                text = f"{opt} 값 '{bad}' 은 지원하지 않습니다 (가능: {choices.replace(chr(39), '')})"
            elif message.startswith("unrecognized arguments:"):
                text = "알 수 없는 인자: " + message.split(":", 1)[1].strip()
            else:
                text = message
        self.print_usage(sys.stderr)
        self.exit(2, f"{TAG} 인자 오류: {text}\n")
