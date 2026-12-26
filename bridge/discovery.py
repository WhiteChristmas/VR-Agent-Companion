"""Advertise a running bridge only on the private IPv4 interface it listens on."""
import asyncio
from asyncio import sleep
from contextlib import asynccontextmanager
from ipaddress import IPv4Address
import os

SERVICE = "_vrcompanion._tcp.local."


def eligible(host):
    try:
        ip = IPv4Address(host)
    except ValueError:
        return False
    return (ip.packed[0] == 10 or ip.packed[:2] == bytes([192, 168])
            or ip.packed[0] == 172 and 16 <= ip.packed[1] <= 31)


async def advertise(host, port, *, tls=False, fingerprint="", host_id=""):
    from zeroconf import IPVersion, ServiceInfo
    from zeroconf.asyncio import AsyncZeroconf

    suffix = host.replace(".", "-")
    properties = {
        "tls": "1" if tls else "0",
        "fp": (fingerprint or "")[:16],
        "host_id": (host_id or "")[:16],
    }
    info = ServiceInfo(SERVICE, f"VR Agent {suffix}.{SERVICE}", parsed_addresses=[host],
                       port=port, server=f"vr-agent-{suffix}.local.", properties=properties)
    az = AsyncZeroconf(interfaces=[host], ip_version=IPVersion.V4Only)
    try:
        await az.async_register_service(info)
        await asyncio.Future()
    finally:
        await az.async_close()


@asynccontextmanager
async def discovery(host, port, *, tls=False, fingerprint="", host_id=""):
    async def run():
        delay = 2
        while True:
            try:
                if tls or fingerprint or host_id:
                    await advertise(host, port, tls=tls, fingerprint=fingerprint, host_id=host_id)
                else:
                    await advertise(host, port)
                return
            except (ImportError, ValueError, TypeError) as exc:
                print(f"LAN discovery unavailable ({type(exc).__name__}). Manual connections still work.", flush=True)
                return
            except Exception as exc:
                # Zeroconf can raise RuntimeError while the selected adapter is unavailable.
                # Never switch interfaces or restart the WebSocket server to recover.
                if delay == 2:
                    print(f"LAN discovery retrying ({type(exc).__name__}). Manual connections still work.", flush=True)
                await sleep(delay)
                delay = min(delay * 2, 60)

    enabled = eligible(host) and os.getenv("VR_DISCOVERY", "1") != "0"
    task = asyncio.create_task(run()) if enabled else None
    try:
        yield
    finally:
        if task:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
