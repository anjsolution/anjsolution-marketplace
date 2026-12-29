"""첨부 — 공고번호 → 첨부 목록 → 파일 하나씩 GET (검색 도구와 무관하게 동작).

다운로드는 `links.download_url` 의 GET 한 번(쿠키·키 불필요). 받은 뒤 목록의 크기와 확장자별 시그니처를 확인한다.
이 URL 이 막히면 RAONK(AES) 경로가 대체 수단으로 있다 — references/nara-API-재조사.md.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from . import normalize as nz
from .notice import classify, fetch_attachments, fetch_detail
from .transport import Client

SIGNATURES = {  # 확장자 → 파일 앞부분. 목록에 없는 확장자는 크기만 본다
    ".pdf": [b"%PDF"], ".hwpx": [b"PK"], ".zip": [b"PK"], ".xlsx": [b"PK"], ".docx": [b"PK"], ".pptx": [b"PK"],
    ".hwp": [b"\xd0\xcf\x11\xe0"], ".xls": [b"\xd0\xcf\x11\xe0"], ".doc": [b"\xd0\xcf\x11\xe0"],
    ".dwg": [b"AC10"], ".jpg": [b"\xff\xd8"], ".png": [b"\x89PNG"],
}


def safe_name(name: str, limit: int = 100) -> str:
    text = re.sub(r'[\\/:*?"<>|\x00-\x1f]', "_", name).strip(" .") or "첨부"
    if len(text) > limit:
        stem, dot, ext = text.rpartition(".")
        text = (stem[: limit - len(ext) - 1] + dot + ext) if dot and len(ext) <= 10 else text[:limit]
    return text


def notice_files(client: Client, no: str, ord_: str) -> tuple[str, list[dict[str, Any]]]:
    """(공고명, 첨부 목록). 상세가 없는 공고(민간·기타)는 첨부도 없다."""
    cls = classify(client, no, ord_)
    detail = fetch_detail(client, no, ord_, str(cls.get("prcmBsneSeCd") or ""))
    if detail is None:
        return "", []
    m = detail.get("dmItemMap") or {}
    return nz.clean(m.get("bidPbancNm")), fetch_attachments(client, m.get("itemPbancUntyAtchFileNo"), no, ord_)


def check(content: bytes, file: dict[str, Any]) -> str | None:
    """문제가 있으면 사유, 없으면 None."""
    if file.get("크기") and len(content) != file["크기"]:
        return f"크기 불일치 (목록 {file['크기']}B, 받음 {len(content)}B)"
    sigs = SIGNATURES.get(Path(file["파일명"]).suffix.lower())
    if sigs and not any(content.startswith(s) for s in sigs):
        return f"파일 형식 불일치 (앞부분 {content[:8]!r})"
    return None


def download(client: Client, file: dict[str, Any], folder: Path, *, skip_existing: bool) -> dict[str, Any]:
    target = folder / safe_name(file["파일명"])
    row = {"파일": target.name, "크기": file.get("크기"), "경로": str(target)}
    if skip_existing and target.exists() and file.get("크기") and target.stat().st_size == file["크기"]:
        return {**row, "상태": "스킵"}
    content = client.get_bytes(file["다운로드"]).content
    problem = check(content, file)
    if problem:
        return {**row, "상태": "실패", "종류": "file", "메시지": problem}
    folder.mkdir(parents=True, exist_ok=True)
    target.write_bytes(content)
    return {**row, "상태": "성공"}
