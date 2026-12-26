"""Explicit, sanitized cross-character summary sharing (M2)."""

from __future__ import annotations

import re

VALID_CHARACTERS = ("naiwa", "whale", "dragon")
CHARACTER_LABELS = {
    "naiwa": "奶蛙",
    "whale": "DeepSeek 大肥鱼",
    "dragon": "GPT 龙娘",
}

_SECRET_RE = re.compile(
    r"(?:-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----"
    r"|\bsk-[A-Za-z0-9_-]{12,}"
    r"|\bAIza[A-Za-z0-9_-]{20,}"
    r"|\bghp_[A-Za-z0-9]{20,}"
    r"|\bBearer\s+\S+"
    r"|\b(?:api[_-]?key|token|secret|password)\s*[:=]\s*\S+)",
    re.I,
)
_PHOTO_RE = re.compile(
    r"(?:data:image/|/9j/[A-Za-z0-9+/=]{16,}|[A-Za-z0-9+/]{64,}={0,2})",
    re.I,
)
_CLI_RE = re.compile(
    r'"type"\s*:\s*"(?:item\.completed|item\.started|command_execution|turn\.started|turn\.completed)"'
    r'|"aggregated_output"\s*:'
    r'|^[ \t]*\$ .+\n[ \t]*\S+',
    re.I | re.M,
)
_TRANSCRIPT_RE = re.compile(
    r"^[ \t]*(?:USER|AGENT|SYSTEM)\s*:"
    r"|^[ \t]*(?:你|奶蛙|大肥鱼|龙娘)[：:].+\n[ \t]*(?:你|奶蛙|大肥鱼|龙娘)[：:]",
    re.I | re.M | re.S,
)


def sanitize_share_summary(raw: str) -> tuple[str, str | None]:
    """Validate and clean a summary before cross-character sharing.

    Returns `(clean_summary, blocked_reason)`. Raw secrets, photos/binary blobs,
    CLI JSONL/logs, and multi-line conversation transcripts are strictly blocked.
    """
    if not isinstance(raw, str):
        return "", "共享摘要不能为空。"
    text = raw.strip()
    if not text:
        return "", "共享摘要不能为空。"
    if _SECRET_RE.search(text):
        return "", "共享摘要不能包含密钥、令牌或凭据。"
    if _PHOTO_RE.search(text):
        return "", "照片与二进制图片数据不能进入共享摘要。"
    if _CLI_RE.search(text):
        return "", "CLI 原始输出与 JSONL 日志不能进入共享摘要。"
    if _TRANSCRIPT_RE.search(text):
        return "", "原始对话记录不能直接进入共享摘要，请提炼简洁摘要。"
    clean = re.sub(r"\s+", " ", text).strip()
    if not clean:
        return "", "共享摘要不能为空。"
    return clean[:240], None


def build_share_preview(source_character: str, target_character: str, raw_summary: str) -> dict:
    """Build a non-persistent preview for user confirmation."""
    if source_character not in VALID_CHARACTERS or target_character not in VALID_CHARACTERS:
        return {
            "ok": False,
            "sourceCharacter": source_character,
            "targetCharacter": target_character,
            "summary": "",
            "blockedReason": "无效的来源或目标角色。",
        }
    if source_character == target_character:
        return {
            "ok": False,
            "sourceCharacter": source_character,
            "targetCharacter": target_character,
            "summary": "",
            "blockedReason": "来源角色与目标角色不能相同。",
        }
    clean, blocked = sanitize_share_summary(raw_summary)
    return {
        "ok": blocked is None,
        "sourceCharacter": source_character,
        "targetCharacter": target_character,
        "summary": clean,
        "blockedReason": blocked,
    }
