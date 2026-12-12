from __future__ import annotations

import logging
import re
from pathlib import Path
from typing import Any

import httpx
import yaml

from app.collectors.base import BaseCollector, DiscoveredProxyRoute, DiscoveryResult
from app.config import Settings, get_settings

logger = logging.getLogger(__name__)

NGINX_SERVER_NAME_RE = re.compile(r"server_name\s+([^;]+);")
NGINX_PROXY_PASS_RE = re.compile(r"proxy_pass\s+([^;]+);")
NGINX_SSL_RE = re.compile(r"listen\s+[^;]*443[^;]*ssl", re.IGNORECASE)


def parse_nginx_config(text: str) -> list[DiscoveredProxyRoute]:
    routes: list[DiscoveredProxyRoute] = []
    # Split heuristically on server blocks
    blocks = re.split(r"server\s*\{", text)
    for block in blocks[1:]:
        names_m = NGINX_SERVER_NAME_RE.search(block)
        pass_m = NGINX_PROXY_PASS_RE.search(block)
        if not names_m or not pass_m:
            continue
        target_url = pass_m.group(1).strip()
        tls_enabled = bool(NGINX_SSL_RE.search(block))
        for domain in names_m.group(1).split():
            domain = domain.strip()
            if domain and domain != "_":
                routes.append(
                    DiscoveredProxyRoute(
                        domain=domain,
                        target_url=target_url,
                        provider="nginx",
                        is_external=False,
                        tls_enabled=tls_enabled,
                    )
                )
    return routes


def parse_cloudflare_tunnel_yaml(text: str) -> list[DiscoveredProxyRoute]:
    routes: list[DiscoveredProxyRoute] = []
    data: Any = yaml.safe_load(text) or {}
    for entry in data.get("ingress", []):
        if not isinstance(entry, dict):
            continue
        hostname = entry.get("hostname")
        service = entry.get("service")
        if hostname and service and not str(service).startswith("http_status:"):
            routes.append(
                DiscoveredProxyRoute(
                    domain=str(hostname).strip(),
                    target_url=str(service).strip(),
                    provider="cloudflare_tunnel",
                    is_external=True,
                    tls_enabled=True,
                )
            )
    return routes


class ReverseProxyCollector(BaseCollector):
    name = "reverse_proxy"

    def __init__(
        self,
        settings: Settings | None = None,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self._client = client

    def is_enabled(self) -> bool:
        return bool(
            self.settings.proxy_enabled
            and (
                self.settings.nginx_config_dir
                or self.settings.cloudflare_tunnel_config
                or self.settings.traefik_api_url
            )
        )

    async def collect(self) -> DiscoveryResult:
        result = DiscoveryResult(source=self.name)
        if not self.is_enabled() and self._client is None:
            return result

        if self.settings.nginx_config_dir:
            nginx_dir = Path(self.settings.nginx_config_dir)
            if nginx_dir.exists():
                for cfg in nginx_dir.glob("*.conf"):
                    try:
                        result.proxy_routes.extend(parse_nginx_config(cfg.read_text(encoding="utf-8")))
                    except Exception as exc:
                        result.warnings.append(f"nginx {cfg.name}: {exc}")

        if self.settings.cloudflare_tunnel_config:
            cf_path = Path(self.settings.cloudflare_tunnel_config)
            if cf_path.exists():
                try:
                    result.proxy_routes.extend(
                        parse_cloudflare_tunnel_yaml(cf_path.read_text(encoding="utf-8"))
                    )
                except Exception as exc:
                    result.warnings.append(f"cloudflared: {exc}")

        if self.settings.traefik_api_url or self._client is not None:
            owns_client = self._client is None
            client = self._client or httpx.AsyncClient(
                base_url=self.settings.traefik_api_url.rstrip("/"), timeout=8.0
            )
            try:
                resp = await client.get("/api/http/routers")
                resp.raise_for_status()
                for item in resp.json():
                    rule = item.get("rule", "")
                    m = re.search(r"Host\(`([^`]+)`\)", rule)
                    if m:
                        result.proxy_routes.append(
                            DiscoveredProxyRoute(
                                domain=m.group(1),
                                target_url=item.get("service", ""),
                                provider="traefik",
                                is_external=False,
                                tls_enabled=bool(item.get("tls")),
                            )
                        )
            except Exception as exc:
                result.warnings.append(f"traefik: {exc}")
            finally:
                if owns_client:
                    await client.aclose()

        return result
