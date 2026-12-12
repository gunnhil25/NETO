import asyncio
import pytest

from app.collectors.service_prober import AsyncServiceProber
from app.config import Settings


class _FakeWriter:
    def __init__(self, cert: dict | None = None) -> None:
        self._cert = cert
        self.written = b""

    def write(self, data: bytes) -> None:
        self.written += data

    async def drain(self) -> None:
        return None

    def close(self) -> None:
        return None

    async def wait_closed(self) -> None:
        return None

    def get_extra_info(self, name: str):
        if name == "ssl_object" and self._cert is not None:
            class _SslObj:
                def __init__(self, c: dict) -> None:
                    self._c = c

                def getpeercert(self) -> dict:
                    return self._c

            return _SslObj(self._cert)
        return None


class _FakeReader:
    def __init__(self, payload: bytes) -> None:
        self._payload = payload

    async def read(self, n: int = -1) -> bytes:
        return self._payload


@pytest.mark.asyncio
async def test_service_prober_extracts_http_title_and_tls_cn(monkeypatch) -> None:
    async def fake_open_connection(host: str, port: int, ssl=None):
        if port == 443:
            cert = {"subject": ((("commonName", "pve-01.lab.home.arpa"),),)}
            return (
                _FakeReader(b"HTTP/1.1 200 OK\r\n\r\n<html><title>Proxmox VE</title></html>"),
                _FakeWriter(cert=cert),
            )
        if port == 22:
            return _FakeReader(b"SSH-2.0-OpenSSH_9.6\r\n"), _FakeWriter()
        raise OSError("Connection refused")

    monkeypatch.setattr(asyncio, "open_connection", fake_open_connection)

    settings = Settings(
        prober_enabled=True,
        prober_ports="22,80,443",
        prober_timeout_seconds=0.5,
        prober_concurrency=8,
    )
    prober = AsyncServiceProber(settings=settings, target_ips=["10.10.20.10"])
    result = await prober.collect()

    assert result.source == "service_prober"
    ports = {s.port: s for s in result.services}
    assert set(ports.keys()) == {22, 443}
    assert ports[22].service_name == "ssh"
    assert ports[443].service_name == "https"
    assert ports[443].http_title == "Proxmox VE"
    assert ports[443].tls_cn == "pve-01.lab.home.arpa"
    assert ports[443].url == "https://10.10.20.10"
