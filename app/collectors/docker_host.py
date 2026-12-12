from __future__ import annotations

import json
import logging
from typing import Any

import httpx

from app.collectors.base import BaseCollector, DiscoveredContainer, DiscoveryResult
from app.config import Settings, get_settings

logger = logging.getLogger(__name__)


class DockerHostCollector(BaseCollector):
    name = "docker_host"

    def __init__(
        self,
        settings: Settings | None = None,
        client: httpx.AsyncClient | None = None,
        host_override: str | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self._client = client
        self._host_override = host_override

    def is_enabled(self) -> bool:
        return bool(self.settings.docker_enabled)

    async def collect(self) -> DiscoveryResult:
        result = DiscoveryResult(source=self.name)
        if not self.is_enabled() and self._client is None:
            return result

        if self._client is not None:
            await self._poll_host(
                self._client, self._host_override or "docker-host", result
            )
            return result

        try:
            hosts: list[dict[str, Any]] = json.loads(self.settings.docker_hosts_json or "[]")
        except json.JSONDecodeError as exc:
            result.warnings.append(f"Invalid DOCKER_HOSTS_JSON: {exc}")
            return result

        for cfg in hosts:
            api_url = cfg.get("api_url")
            hostname = cfg.get("node_hostname")
            if not api_url or not hostname:
                continue
            headers = {}
            if cfg.get("token"):
                headers["Authorization"] = f"Bearer {cfg['token']}"
            async with httpx.AsyncClient(
                base_url=api_url.rstrip("/"), headers=headers, timeout=8.0, verify=False
            ) as client:
                await self._poll_host(client, hostname, result)

        return result

    async def _poll_host(
        self, client: httpx.AsyncClient, node_hostname: str, result: DiscoveryResult
    ) -> None:
        try:
            resp = await client.get("/containers/json?all=1")
            resp.raise_for_status()
            for item in resp.json():
                cid = str(item.get("Id", ""))[:12]
                names = item.get("Names") or []
                name = str(names[0]).lstrip("/") if names else cid
                labels = item.get("Labels") or {}
                ports: list[str] = []
                for p in item.get("Ports") or []:
                    pub = p.get("PublicPort")
                    priv = p.get("PrivatePort")
                    proto = p.get("Type", "tcp")
                    if pub and priv:
                        ports.append(f"{pub}->{priv}/{proto}")
                    elif priv:
                        ports.append(f"{priv}/{proto}")
                result.containers.append(
                    DiscoveredContainer(
                        node_hostname=node_hostname,
                        container_id=cid,
                        name=name,
                        image=item.get("Image", "unknown"),
                        status=str(item.get("State", "unknown")),
                        ports=sorted(set(ports)),
                        compose_project=labels.get("com.docker.compose.project"),
                    )
                )
        except Exception as exc:
            logger.warning("Docker host collector error for %s: %s", node_hostname, exc)
            result.warnings.append(f"{node_hostname}: {exc}")
