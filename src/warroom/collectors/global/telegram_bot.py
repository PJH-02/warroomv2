"""Telegram Bot API update collector."""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

from warroom.models.enums import CountryScope, EvidenceCategory, PacketBucket, TranslationStatus
from warroom.models.evidence import Evidence

FetchJson = Callable[[str], object]
Clock = Callable[[], datetime]


def telegram_updates_url(
    token: str,
    *,
    offset: int | None = None,
    allowed_updates: list[str] | None = None,
    limit: int = 100,
    timeout: int = 0,
) -> str:
    params: dict[str, str] = {"limit": str(limit), "timeout": str(timeout)}
    if offset is not None:
        params["offset"] = str(offset)
    if allowed_updates:
        params["allowed_updates"] = json.dumps(allowed_updates)
    return f"https://api.telegram.org/bot{token}/getUpdates?{urlencode(params)}"


def collect_telegram_updates(
    *,
    token: str,
    chat_ids: list[str],
    fetch_json: FetchJson,
    clock: Clock,
    allowed_updates: list[str] | None = None,
    offset_file: str | None = None,
) -> list[Evidence]:
    """Collect text-like Telegram updates visible to the configured bot."""

    offset = _read_offset(offset_file)
    payload = fetch_json(
        telegram_updates_url(
            token,
            offset=offset,
            allowed_updates=allowed_updates or ["message", "channel_post"],
        )
    )
    if not isinstance(payload, dict) or payload.get("ok") is not True:
        return []
    raw_updates = payload.get("result")
    if not isinstance(raw_updates, list):
        return []

    allowed_chat_ids = set(chat_ids)
    evidence: list[Evidence] = []
    max_update_id = offset - 1 if offset is not None else None
    for raw in raw_updates:
        if not isinstance(raw, dict):
            continue
        update_id = raw.get("update_id")
        if isinstance(update_id, int):
            max_update_id = update_id if max_update_id is None else max(max_update_id, update_id)
        message = _message_from_update(raw)
        if message is None:
            continue
        chat = message.get("chat")
        if not isinstance(chat, dict):
            continue
        chat_id = str(chat.get("id", ""))
        username = str(chat.get("username", ""))
        if (
            allowed_chat_ids
            and chat_id not in allowed_chat_ids
            and username not in allowed_chat_ids
        ):
            continue
        text = _message_text(message)
        if not text:
            continue
        message_id = str(message.get("message_id", "0"))
        observed_at = _message_datetime(message, clock)
        title = _clip_title(text)
        evidence.append(
            Evidence(
                evidence_id=f"telegram:{chat_id}:{message_id}",
                provider="Telegram Bot API",
                source_family="telegram",
                category=EvidenceCategory.NEWS,
                country_scope=CountryScope.GLOBAL,
                title=title,
                summary=text[:500],
                observed_at=observed_at,
                published_at=observed_at,
                source_url=f"https://t.me/{username}/{message_id}" if username else "https://telegram.org/",
                packet_targets=[PacketBucket.GLOBAL_SPILLOVER],
                translation_status=TranslationStatus.NOT_NEEDED,
                source_quality_score=0.45,
                importance_score=0.55,
                metadata={
                    "chat_id": chat_id,
                    "chat_title": chat.get("title"),
                    "username": username or None,
                    "message_id": message_id,
                },
            )
        )
    if max_update_id is not None and offset_file:
        _write_offset(offset_file, max_update_id + 1)
    return evidence


def _message_from_update(update: dict[str, Any]) -> dict[str, Any] | None:
    for key in ("channel_post", "message", "edited_channel_post", "edited_message"):
        value = update.get(key)
        if isinstance(value, dict):
            return value
    return None


def _message_text(message: dict[str, Any]) -> str:
    text = message.get("text") or message.get("caption")
    return text.strip() if isinstance(text, str) else ""


def _message_datetime(message: dict[str, Any], clock: Clock) -> datetime:
    value = message.get("date")
    if isinstance(value, int):
        return datetime.fromtimestamp(value, tz=UTC)
    return clock()


def _read_offset(offset_file: str | None) -> int | None:
    if not offset_file:
        return None
    path = Path(offset_file)
    if not path.exists():
        return None
    try:
        return int(path.read_text(encoding="utf-8").strip())
    except ValueError:
        return None


def _write_offset(offset_file: str, offset: int) -> None:
    path = Path(offset_file)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(str(offset), encoding="utf-8")


def _clip_title(text: str) -> str:
    compact = " ".join(text.split())
    return compact[:117] + "..." if len(compact) > 120 else compact
