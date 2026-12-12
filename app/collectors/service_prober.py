from __future__ import annotations

import asyncio
import logging
import re
import ssl
from datetime import datetime, timezone
from typing import Optional

from app.collectors.base import BaseCollector, DiscoveredService, DiscoveryResult
from app.config import Settings, get_settings

logger = logging.getLogger(__name__)

TITLE_RE = re.compile(r"<title[^>]*>(.*?)</title>", re.IGNORECASE | re.DOTALL)

PORT_SERVICE_NAMES: dict[int, str] = {
    22: "ssh",
    53: "dns",
    80: "http",
    443: "https",
    445: "smb",
    3000: "http",
    3389: "rdp",
    5432: "postgresql",
    8000: "http",
    8006: "https",
    8080: "http",
    8123: "http",
    8443: "https",
    9000: "http",
    9090: "http",
}

HTTP_PORTS = {80, 3000, 8000, 8080, 8123, 9000, 9090}
HTTPS_PORTS = {443, 8006, 8443}


class AsyncServiceProber(BaseCollector):
    name = "service_prober"

    def __init__(
        self,
        settings: Settings | None = None,
        target_ips: list[str] | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.target_ips = target_ips or []

    def is_enabled(self) -> bool:
        return bool(self.settings.prober_enabled)

    async def collect(self) -> DiscoveryResult:
        result = DiscoveryResult(source=self.name)
        if not self.is_enabled() or not self.target_ips:
            return result

        sem = asyncio.Semaphore(self.settings.prober_concurrency)
        ports = self.settings.prober_port_list
        tasks = [
            self._probe_with_sem(sem, ip, port)
            for ip in sorted(set(self.target_ips))
            for port in ports
        ]
        found = await asyncio.gather(*tasks, return_exceptions=True)
        for item in found:
            if isinstance(item, DiscoveredService):
                result.services.append(item)
        return result

    async def _probe_with_sem(
        self, sem: asyncio.Semaphore, ip: str, port: int
    ) -> Optional[DiscoveredService]:
        async with sem:
            return await self.probe_port(ip, port)

    async def probe_port(self, ip: str, port: int) -> Optional[DiscoveredService]:
        timeout = self.settings.prober_timeout_seconds
        try:
            reader, writer = await asyncio.wait_for(
                asyncio.open_connection(ip, port), timeout=timeout
            )
            writer.close()
            try:
                await writer.wait_closed()
            except Exception:
                pass
        except Exception:
            return None

        svc_name = PORT_SERVICE_NAMES.get(port, f"tcp-{port}")
        http_title: Optional[str] = None
        tls_cn: Optional[str] = None
        url: Optional[str] = None

        if port in HTTP_PORTS or port in HTTPS_PORTS:
            scheme = "https" if port in HTTPS_PORTS else "http"
            default_port = 443 if scheme == "https" else 80
            url = f"{scheme}://{ip}" if port == default_port else f"{scheme}://{ip}:{port}"
            http_title, tls_cn, tls_expires_at = await self._probe_http_meta(
                ip, port, use_tls=(scheme == "https"), timeout=timeout
            )
        else:
            tls_expires_at = None

        return DiscoveredService(
            ip_address=ip,
            port=port,
            protocol="tcp",
            service_name=svc_name,
            http_title=http_title,
            tls_cn=tls_cn,
            tls_expires_at=tls_expires_at,
            url=url,
            is_online=True,
        )

    async def _probe_http_meta(
        self, ip: str, port: int, *, use_tls: bool, timeout: float
    ) -> tuple[Optional[str], Optional[str], Optional[datetime]]:
        ssl_ctx = None
        if use_tls:
            ssl_ctx = ssl.create_default_context()
            ssl_ctx.check_hostname = False
            ssl_ctx.verify_mode = ssl.CERT_NONE

        try:
            reader, writer = await asyncio.wait_for(
                asyncio.open_connection(ip, port, ssl=ssl_ctx), timeout=timeout
            )
        except Exception:
            return None, None, None

        tls_cn: Optional[str] = None
        tls_expires_at: Optional[datetime] = None
        http_title: Optional[str] = None
        try:
            if use_tls:
                ssl_obj = writer.get_extra_info("ssl_object")
                if ssl_obj is not None:
                    cert = ssl_obj.getpeercert()
                    if cert:
                        for rdn in cert.get("subject", ()):
                            for key, val in rdn:
                                if key == "commonName":
                                    tls_cn = val
                        not_after = cert.get("notAfter")
                        if not_after:
                            try:
                                ts = ssl.cert_time_to_seconds(not_after)
                                tls_expires_at = datetime.fromtimestamp(ts, tz=timezone.utc)
                            except Exception:
                                pass

            req = f"GET / HTTP/1.1\r\nHost: {ip}\r\nConnection: close\r\nUser-Agent: NETO/0.1\r\n\r\n"
            writer.write(req.encode("ascii"))
            await writer.drain()
            raw = await asyncio.wait_for(reader.read(8192), timeout=timeout)
            text = raw.decode("utf-8", errors="ignore")
            m = TITLE_RE.search(text)
            if m:
                http_title = re.sub(r"\s+", " ", m.group(1)).strip()[:250]
        except Exception:
            pass
        finally:
            writer.close()
            try:
                await writer.wait_closed()
            except Exception:
                pass

        return http_title, tls_cn, tls_expires_at
