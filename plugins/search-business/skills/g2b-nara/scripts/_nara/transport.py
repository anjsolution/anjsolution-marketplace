"""나라장터 웹 내부 API 호출 — 세션·화면 헤더(menu-info)·요청 간격·재시도.

모든 API 가 같은 모양이라(POST JSON, 본문은 `{데이터맵: {...}}`, 헤더 `menu-info` = 그 API 를 부르는 화면)
호출은 이 모듈 하나로 끝난다. API 마다 다른 것은 `endpoints.json` 에만 있다.

실측 조건(2026-12): 세션 쿠키(메인 GET 한 번)가 없거나 menu-info 가 그 API 의 화면 값이 아니면
403 `ErrorCode -801`. User-Agent·Referer·submissionid 는 검사하지 않는다.
"""
from __future__ import annotations

import copy
import json
import threading
import time
from pathlib import Path
from typing import Any

import requests

from .errors import G2bError

BASE_URL = "https://www.g2b.go.kr"
USER_AGENT = "Mozilla/5.0 (search-business g2b-nara)"
REQUEST_INTERVAL_SECONDS = 0.5   # 요청 예절 — 연속 호출 사이 최소 간격
MAX_RETRIES = 2                  # 연결 오류·5xx 만 재시도. 4xx 는 사이트 응답이라 재시도하지 않는다
TIMEOUT_SECONDS = 60

_REGISTRY = json.loads((Path(__file__).with_name("endpoints.json")).read_text(encoding="utf-8"))
ENDPOINTS: dict[str, dict[str, Any]] = _REGISTRY["endpoints"]
SCREENS: dict[str, dict[str, str]] = _REGISTRY["screens"]


class Client:
    def __init__(self, *, max_retries: int = MAX_RETRIES, interval: float = REQUEST_INTERVAL_SECONDS,
                 session: requests.Session | None = None):
        self.session = session or requests.Session()
        self.session.headers.update({"User-Agent": USER_AGENT})
        self.max_retries = max_retries
        self.interval = interval
        self._warm = False
        self._lock = threading.Lock()
        self._last = 0.0

    # ── 내부 ────────────────────────────────────────────────────────────
    def _throttle(self) -> None:
        with self._lock:
            wait = self._last + self.interval - time.monotonic()
            if wait > 0:
                time.sleep(wait)
            self._last = time.monotonic()

    def warm(self, force: bool = False) -> None:
        """메인 페이지를 한 번 열어 세션 쿠키를 받는다(SSO 302 를 거친다)."""
        if self._warm and not force:
            return
        self._throttle()
        self.session.get(BASE_URL + "/", timeout=TIMEOUT_SECONDS).raise_for_status()
        self._warm = True

    def _send(self, method: str, url: str, **kw: Any) -> requests.Response:
        last_exc: Exception | None = None
        for attempt in range(self.max_retries + 1):
            self._throttle()
            try:
                res = self.session.request(method, url, timeout=TIMEOUT_SECONDS, **kw)
                if res.status_code >= 500 and attempt < self.max_retries:
                    time.sleep(1 + attempt)
                    continue
                return res
            except (requests.exceptions.ConnectionError, requests.exceptions.Timeout) as exc:
                last_exc = exc
                if attempt < self.max_retries:
                    time.sleep(1 + attempt)
        assert last_exc is not None
        raise last_exc

    # ── 공개 ────────────────────────────────────────────────────────────
    def call(self, name: str, fields: dict[str, Any] | None = None) -> dict[str, Any]:
        """endpoints.json 의 `name` API 를 기본 본문 + fields 로 호출해 JSON 을 돌려준다."""
        ep = ENDPOINTS[name]
        body = copy.deepcopy(ep["body"])
        body.update(fields or {})
        headers = {"Content-Type": "application/json;charset=UTF-8", "Accept": "application/json",
                   "menu-info": json.dumps(SCREENS[ep["screen"]], separators=(",", ":"))}
        payload = json.dumps({ep["datamap"]: body}, ensure_ascii=False).encode("utf-8")
        self.warm()
        res = self._send("POST", BASE_URL + ep["path"], data=payload, headers=headers)
        if res.status_code == 403:
            # 세션 만료로도 403 -801 이 난다 — 세션을 새로 받아 한 번만 더 시도한다
            self.warm(force=True)
            res = self._send("POST", BASE_URL + ep["path"], data=payload, headers=headers)
        res.raise_for_status()
        try:
            data = res.json()
        except ValueError as exc:
            raise G2bError(f"{name}: JSON 이 아닌 응답", api=ep["path"], status=res.status_code) from exc
        code = data.get("ErrorCode")
        if code not in (None, 0, "0"):
            raise G2bError(f"{name}: {data.get('ErrorMsg')} (ErrorCode {code})", api=ep["path"],
                           status=res.status_code)
        return data

    def get_bytes(self, url: str) -> requests.Response:
        """첨부 GET — 쿠키가 필요 없지만 같은 간격·재시도 규칙을 쓴다."""
        res = self._send("GET", url)
        res.raise_for_status()
        return res
