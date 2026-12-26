"""Device pairing, Windows DPAPI credential storage, and revocation."""

from __future__ import annotations

import asyncio
import contextlib
import ctypes
from ctypes import wintypes
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import secrets
import sys
import time
from typing import Any, Callable
from uuid import uuid4

DEVICE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{16,64}$")
CRYPTPROTECT_UI_FORBIDDEN = 0x1


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def sanitize_device_name(value: Any) -> str:
    """Keep printable non-control characters, trimmed and capped at 48 chars."""
    if not isinstance(value, str):
        return "PICO 头显"
    cleaned = "".join(ch for ch in value if ch.isprintable() and ch not in "\r\n\t\x00").strip()
    return cleaned[:48] if cleaned else "PICO 头显"


def hash_token(salt_hex: str, token: str) -> str:
    """Hash a device token with its per-device random salt."""
    return hashlib.sha256(f"{salt_hex}:{token}".encode("utf-8")).hexdigest()


def default_pairing_path() -> Path:
    base = Path(os.environ.get("LOCALAPPDATA") or (Path.home() / "AppData" / "Local"))
    return base / "VRCompanion" / "paired_devices.dpapi"


class _DATA_BLOB(ctypes.Structure):
    _fields_ = [
        ("cbData", wintypes.DWORD),
        ("pbData", ctypes.POINTER(ctypes.c_ubyte)),
    ]


def _get_crypt_funcs():
    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

    protect = crypt32.CryptProtectData
    protect.argtypes = [
        ctypes.POINTER(_DATA_BLOB),
        wintypes.LPCWSTR,
        ctypes.POINTER(_DATA_BLOB),
        ctypes.c_void_p,
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.POINTER(_DATA_BLOB),
    ]
    protect.restype = wintypes.BOOL

    unprotect = crypt32.CryptUnprotectData
    unprotect.argtypes = [
        ctypes.POINTER(_DATA_BLOB),
        ctypes.POINTER(wintypes.LPWSTR),
        ctypes.POINTER(_DATA_BLOB),
        ctypes.c_void_p,
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.POINTER(_DATA_BLOB),
    ]
    unprotect.restype = wintypes.BOOL

    local_free = kernel32.LocalFree
    local_free.argtypes = [ctypes.c_void_p]
    local_free.restype = ctypes.c_void_p

    return protect, unprotect, local_free


def dpapi_protect(data: bytes) -> bytes:
    """Encrypt bytes for the current Windows user account using DPAPI."""
    if sys.platform != "win32":
        raise OSError("Windows DPAPI is only available on Windows")
    protect, _, local_free = _get_crypt_funcs()
    buf = (ctypes.c_ubyte * len(data)).from_buffer_copy(data) if data else (ctypes.c_ubyte * 1)()
    in_blob = _DATA_BLOB(len(data), buf)
    out_blob = _DATA_BLOB()
    if not protect(ctypes.byref(in_blob), "VRCompanionPairing", None, None, None,
                   CRYPTPROTECT_UI_FORBIDDEN, ctypes.byref(out_blob)):
        err = ctypes.get_last_error()
        raise OSError(err, "CryptProtectData failed")
    try:
        return ctypes.string_at(out_blob.pbData, out_blob.cbData)
    finally:
        if out_blob.pbData:
            local_free(ctypes.cast(out_blob.pbData, ctypes.c_void_p))


def dpapi_unprotect(blob: bytes) -> bytes:
    """Decrypt bytes previously protected by dpapi_protect for this Windows user."""
    if sys.platform != "win32":
        raise OSError("Windows DPAPI is only available on Windows")
    _, unprotect, local_free = _get_crypt_funcs()
    buf = (ctypes.c_ubyte * len(blob)).from_buffer_copy(blob) if blob else (ctypes.c_ubyte * 1)()
    in_blob = _DATA_BLOB(len(blob), buf)
    out_blob = _DATA_BLOB()
    desc = wintypes.LPWSTR()
    if not unprotect(ctypes.byref(in_blob), ctypes.byref(desc), None, None, None,
                     CRYPTPROTECT_UI_FORBIDDEN, ctypes.byref(out_blob)):
        err = ctypes.get_last_error()
        raise OSError(err, "CryptUnprotectData failed")
    try:
        return ctypes.string_at(out_blob.pbData, out_blob.cbData)
    finally:
        if desc:
            local_free(ctypes.cast(desc, ctypes.c_void_p))
        if out_blob.pbData:
            local_free(ctypes.cast(out_blob.pbData, ctypes.c_void_p))


class DpapiStore:
    """Atomic Windows DPAPI-encrypted JSON store for paired device records."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = Path(path) if path is not None else default_pairing_path()

    def load(self) -> dict[str, Any] | None:
        if not self.path.exists():
            return None
        try:
            encrypted = self.path.read_bytes()
            raw = dpapi_unprotect(encrypted)
            data = json.loads(raw.decode("utf-8"))
            if not isinstance(data, dict):
                raise ValueError("Invalid store root")
            return data
        except Exception as exc:
            print(f"Pairing store unreadable ({type(exc).__name__}); failing closed.", flush=True)
            return None

    def save(self, data: dict[str, Any]) -> None:
        payload = json.dumps(data, ensure_ascii=True, separators=(",", ":")).encode("utf-8")
        encrypted = dpapi_protect(payload)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_name(f"{self.path.name}.tmp.{os.getpid()}.{uuid4().hex[:6]}")
        try:
            tmp.write_bytes(encrypted)
            os.replace(tmp, self.path)
        finally:
            if tmp.exists():
                with contextlib.suppress(OSError):
                    tmp.unlink()


class MemoryPairingStore:
    """In-memory pairing store for unit tests."""

    def __init__(self, initial: dict[str, Any] | None = None) -> None:
        self.data = json.loads(json.dumps(initial)) if initial is not None else None

    def load(self) -> dict[str, Any] | None:
        return json.loads(json.dumps(self.data)) if self.data is not None else None

    def save(self, data: dict[str, Any]) -> None:
        self.data = json.loads(json.dumps(data))


@dataclass
class PendingPair:
    request_id: str
    device_id: str
    device_name: str
    peer: str
    code: str
    future: asyncio.Future[bool]
    expires_at: float


class PairingManager:
    """Tracks paired devices, pending pairing confirmations, and active sockets."""

    def __init__(
        self,
        store: Any = None,
        timeout: float = 60.0,
        max_pending: int = 8,
        on_change: Callable[[], None] | None = None,
    ) -> None:
        self.store = store if store is not None else DpapiStore()
        self.timeout = float(timeout)
        self.max_pending = int(max_pending)
        self.on_change = on_change
        self.pending: dict[str, PendingPair] = {}
        self.pending_by_device: dict[str, str] = {}
        self.active: dict[str, set[Any]] = {}

        loaded = self.store.load()
        host_id = loaded.get("host_id") if isinstance(loaded, dict) else None
        self.host_id = host_id if isinstance(host_id, str) and host_id else uuid4().hex
        self.devices: dict[str, dict[str, Any]] = {}
        if isinstance(loaded, dict) and isinstance(loaded.get("devices"), dict):
            for dev_id, rec in loaded["devices"].items():
                if (
                    isinstance(dev_id, str)
                    and DEVICE_ID_RE.match(dev_id)
                    and isinstance(rec, dict)
                    and isinstance(rec.get("salt"), str)
                    and isinstance(rec.get("token_hash"), str)
                ):
                    self.devices[dev_id] = {
                        "device_id": dev_id,
                        "device_name": sanitize_device_name(rec.get("device_name")),
                        "salt": rec["salt"],
                        "token_hash": rec["token_hash"],
                        "paired_at": str(rec.get("paired_at") or ""),
                        "last_peer": str(rec.get("last_peer") or ""),
                        "last_seen": str(rec.get("last_seen") or ""),
                    }

    def _save(self) -> None:
        self.store.save({"host_id": self.host_id, "devices": self.devices})

    def _notify(self) -> None:
        if self.on_change is not None:
            with contextlib.suppress(Exception):
                self.on_change()

    def list_devices(self) -> list[dict[str, Any]]:
        """Return public metadata only (never salts or token hashes)."""
        items = [
            {
                "deviceId": rec["device_id"],
                "deviceName": rec["device_name"],
                "pairedAt": rec.get("paired_at", ""),
                "lastPeer": rec.get("last_peer", ""),
                "lastSeen": rec.get("last_seen", ""),
                "online": bool(self.active.get(rec["device_id"])),
            }
            for rec in self.devices.values()
        ]
        items.sort(key=lambda item: item["pairedAt"], reverse=True)
        return items

    def verify(self, device_id: Any, token: Any, peer: str | None = None) -> dict[str, str] | None:
        if not isinstance(device_id, str) or not DEVICE_ID_RE.match(device_id):
            return None
        if not isinstance(token, str) or not (16 <= len(token) <= 256):
            return None
        rec = self.devices.get(device_id)
        if rec is None:
            return None
        expected = rec["token_hash"]
        actual = hash_token(rec["salt"], token)
        if not hmac.compare_digest(expected, actual):
            return None
        rec["last_seen"] = _utc_now()
        if peer:
            peer_str = str(peer)
            if rec.get("last_peer") != peer_str:
                rec["last_peer"] = peer_str
                with contextlib.suppress(Exception):
                    self._save()
        return {
            "device_id": device_id,
            "device_name": rec["device_name"],
            "host_id": self.host_id,
        }

    def attach(self, device_id: str, ws: Any) -> None:
        self.active.setdefault(device_id, set()).add(ws)
        self._notify()

    def detach(self, device_id: str, ws: Any) -> None:
        sockets = self.active.get(device_id)
        if not sockets:
            return
        sockets.discard(ws)
        if not sockets:
            self.active.pop(device_id, None)
        self._notify()

    async def request_pair(
        self,
        ws: Any,
        device_id: Any,
        device_name: Any,
        *,
        publish_fn: Callable[..., Any] | None,
        send_fn: Callable[[Any, dict[str, Any]], Any],
        timeout: float | None = None,
    ) -> tuple[str, dict[str, Any]]:
        if not isinstance(device_id, str) or not DEVICE_ID_RE.match(device_id):
            return "invalid", {"detail": "设备标识无效，无法配对。"}
        if publish_fn is None:
            return "unavailable", {"detail": "请在 Windows 控制中心运行服务以同意设备配对。"}

        name = sanitize_device_name(device_name)
        remote = getattr(ws, "remote_address", None)
        peer = str(remote[0]) if remote else "unknown"
        now = time.monotonic()

        existing_id = self.pending_by_device.get(device_id)
        if existing_id is not None:
            existing = self.pending.get(existing_id)
            if existing is not None and not existing.future.done() and now <= existing.expires_at:
                return "busy", {"detail": "该设备已有待确认的配对请求，请在电脑端处理。"}

        if len(self.pending) >= self.max_pending:
            return "busy", {"detail": "待确认的配对请求过多，请稍后再试。"}

        request_id = uuid4().hex
        code = f"{secrets.randbelow(1_000_000):06d}"
        ttl = self.timeout if timeout is None else float(timeout)
        decision: asyncio.Future[bool] = asyncio.get_running_loop().create_future()
        pending = PendingPair(
            request_id=request_id,
            device_id=device_id,
            device_name=name,
            peer=peer,
            code=code,
            future=decision,
            expires_at=now + ttl,
        )
        self.pending[request_id] = pending
        self.pending_by_device[device_id] = request_id
        closed = asyncio.create_task(ws.wait_closed())
        try:
            await send_fn(ws, {
                "type": "pair_status",
                "state": "pending",
                "code": code,
                "expires_in": max(1, int(ttl)),
                "detail": f"配对码 {code} · 请在 Windows 控制中心确认",
            })
            publish_fn(
                type="pair_request",
                id=request_id,
                deviceId=device_id,
                deviceName=name,
                peer=peer,
                code=code,
                expiresIn=max(1, int(ttl)),
            )
            done, _ = await asyncio.wait(
                (closed, decision),
                timeout=max(0.0, ttl),
                return_when=asyncio.FIRST_COMPLETED,
            )
            if closed.done() or getattr(ws, "close_code", None) is not None:
                return "disconnected", {}
            if decision not in done or time.monotonic() > pending.expires_at:
                return "expired", {"detail": "配对请求已超时，请重新发起配对。"}
            if decision.result() is not True:
                return "rejected", {"detail": "电脑端已拒绝配对请求。"}

            token = secrets.token_urlsafe(32)
            salt = secrets.token_hex(16)
            stamp = _utc_now()
            self.devices[device_id] = {
                "device_id": device_id,
                "device_name": name,
                "salt": salt,
                "token_hash": hash_token(salt, token),
                "paired_at": stamp,
                "last_peer": peer,
                "last_seen": stamp,
            }
            self._save()
            self._notify()
            return "paired", {
                "device_id": device_id,
                "host_id": self.host_id,
                "token": token,
                "detail": "配对成功",
            }
        finally:
            self.pending.pop(request_id, None)
            if self.pending_by_device.get(device_id) == request_id:
                self.pending_by_device.pop(device_id, None)
            closed.cancel()
            await asyncio.gather(closed, return_exceptions=True)
            publish_fn(type="pair_request_end", id=request_id)

    def decide(self, request_id: Any, allow: Any) -> bool:
        pending = self.pending.get(request_id)
        if pending is None or pending.future.done():
            return False
        if time.monotonic() > pending.expires_at:
            pending.future.set_result(False)
            return False
        pending.future.set_result(allow is True)
        return True

    async def revoke(self, device_id: Any, *, send_fn: Callable[[Any, dict[str, Any]], Any] | None = None) -> bool:
        if not isinstance(device_id, str):
            return False
        pending_id = self.pending_by_device.get(device_id)
        if pending_id is not None:
            pending = self.pending.get(pending_id)
            if pending is not None and not pending.future.done():
                pending.future.set_result(False)

        removed = self.devices.pop(device_id, None) is not None
        if removed:
            self._save()

        sockets = list(self.active.get(device_id, ()))
        payload = {
            "type": "pair_status",
            "state": "revoked",
            "detail": "此设备已被电脑端撤销配对。",
        }
        for ws in sockets:
            with contextlib.suppress(Exception):
                if send_fn is not None:
                    await send_fn(ws, payload)
                else:
                    await ws.send(json.dumps(payload, ensure_ascii=False))
            with contextlib.suppress(Exception):
                await ws.close(4001, "Device revoked")

        self._notify()
        return removed or bool(sockets)
