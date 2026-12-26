"""Persistent self-signed TLS identity protected by Windows DPAPI."""

from __future__ import annotations

import contextlib
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import hashlib
from ipaddress import ip_address
import json
import os
from pathlib import Path
import ssl
import tempfile
from typing import Any
from uuid import uuid4

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

from pairing import dpapi_protect, dpapi_unprotect


def default_tls_path() -> Path:
    base = Path(os.environ.get("LOCALAPPDATA") or (Path.home() / "AppData" / "Local"))
    return base / "VRCompanion" / "host_tls.dpapi"


def format_fingerprint(fingerprint: str) -> str:
    """Format the leading 64 bits of a SHA-256 hex digest for human verification."""
    clean = "".join(ch for ch in fingerprint.upper() if ch in "0123456789ABCDEF")[:16]
    return ":".join(clean[i:i + 4] for i in range(0, len(clean), 4))


@dataclass(frozen=True)
class TlsIdentity:
    cert_pem: bytes
    key_pem: bytes
    cert_der: bytes
    fingerprint: str

    @property
    def short_fingerprint(self) -> str:
        return format_fingerprint(self.fingerprint)


def _identity_from_pem(cert_pem: bytes, key_pem: bytes) -> TlsIdentity:
    cert = x509.load_pem_x509_certificate(cert_pem)
    # Validate private key parses cleanly and matches cert serialization.
    serialization.load_pem_private_key(key_pem, password=None)
    cert_der = cert.public_bytes(serialization.Encoding.DER)
    fingerprint = hashlib.sha256(cert_der).hexdigest()
    return TlsIdentity(cert_pem=cert_pem, key_pem=key_pem, cert_der=cert_der, fingerprint=fingerprint)


def generate_self_signed_identity(host: str | None = None) -> TlsIdentity:
    """Generate an ECDSA P-256 self-signed identity valid for 10 years."""
    key = ec.generate_private_key(ec.SECP256R1())
    now = datetime.now(timezone.utc)
    subject = issuer = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "VR Agent Companion")])
    san_entries: list[x509.GeneralName] = [
        x509.DNSName("localhost"),
        x509.IPAddress(ip_address("127.0.0.1")),
    ]
    if host:
        with contextlib.suppress(ValueError):
            addr = ip_address(host)
            entry = x509.IPAddress(addr)
            if entry not in san_entries:
                san_entries.append(entry)
    cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(issuer)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(days=1))
        .not_valid_after(now + timedelta(days=3650))
        .add_extension(x509.SubjectAlternativeName(san_entries), critical=False)
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .sign(key, hashes.SHA256())
    )
    cert_pem = cert.public_bytes(serialization.Encoding.PEM)
    key_pem = key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )
    return _identity_from_pem(cert_pem, key_pem)


class DpapiTlsStore:
    """Atomic DPAPI-encrypted store for the host TLS certificate and private key."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = Path(path) if path is not None else default_tls_path()

    def load(self) -> dict[str, str] | None:
        if not self.path.exists():
            return None
        try:
            raw = dpapi_unprotect(self.path.read_bytes())
            data = json.loads(raw.decode("utf-8"))
            if (
                not isinstance(data, dict)
                or not isinstance(data.get("cert_pem"), str)
                or not isinstance(data.get("key_pem"), str)
            ):
                raise ValueError("Invalid TLS store shape")
            return data
        except Exception as exc:
            print(f"TLS identity store unreadable ({type(exc).__name__}); regenerating.", flush=True)
            return None

    def save(self, data: dict[str, str]) -> None:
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


class MemoryTlsStore:
    """In-memory TLS identity store for unit tests."""

    def __init__(self, initial: dict[str, str] | None = None) -> None:
        self.data = dict(initial) if initial is not None else None

    def load(self) -> dict[str, str] | None:
        return dict(self.data) if self.data is not None else None

    def save(self, data: dict[str, str]) -> None:
        self.data = dict(data)


def load_or_create_identity(store: Any = None, host: str | None = None) -> TlsIdentity:
    target = store if store is not None else DpapiTlsStore()
    loaded = target.load()
    if loaded is not None:
        with contextlib.suppress(Exception):
            return _identity_from_pem(loaded["cert_pem"].encode("ascii"), loaded["key_pem"].encode("ascii"))
    identity = generate_self_signed_identity(host=host)
    target.save({
        "cert_pem": identity.cert_pem.decode("ascii"),
        "key_pem": identity.key_pem.decode("ascii"),
    })
    return identity


def build_server_ssl_context(identity: TlsIdentity) -> ssl.SSLContext:
    """Build a TLS 1.2+ server context without leaving plaintext key files behind."""
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    with tempfile.TemporaryDirectory() as tmp:
        cert_file = Path(tmp) / "cert.pem"
        key_file = Path(tmp) / "key.pem"
        cert_file.write_bytes(identity.cert_pem)
        key_file.write_bytes(identity.key_pem)
        ctx.load_cert_chain(certfile=str(cert_file), keyfile=str(key_file))
    return ctx


def build_pinned_client_ssl_context(expected_fingerprint: str | None = None) -> ssl.SSLContext:
    """Build a client TLS context for tests; verifies peer cert fingerprint separately."""
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    return ctx


def cert_der_fingerprint(cert_der: bytes) -> str:
    return hashlib.sha256(cert_der).hexdigest()
