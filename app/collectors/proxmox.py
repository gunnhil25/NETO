from __future__ import annotations

import logging
from typing import Any

import httpx

from app.collectors.base import (
    BaseCollector,
    DiscoveredLink,
    DiscoveredNode,
    DiscoveryResult,
)
from app.config import Settings, get_settings

logger = logging.getLogger(__name__)


class ProxmoxCollector(BaseCollector):
    name = "proxmox"

    def __init__(
        self,
        settings: Settings | None = None,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self._client = client

    def is_enabled(self) -> bool:
        return bool(
            self.settings.proxmox_enabled
            and self.settings.proxmox_url
            and self.settings.proxmox_token_id
            and self.settings.proxmox_token_secret
        )

    def _build_client(self) -> httpx.AsyncClient:
        token = f"PVEAPIToken={self.settings.proxmox_token_id}={self.settings.proxmox_token_secret}"
        return httpx.AsyncClient(
            base_url=self.settings.proxmox_url.rstrip("/"),
            headers={"Authorization": token},
            verify=self.settings.proxmox_verify_ssl,
            timeout=10.0,
        )

    async def collect(self) -> DiscoveryResult:
        result = DiscoveryResult(source=self.name)
        if not self.is_enabled() and self._client is None:
            return result

        owns_client = self._client is None
        client = self._client or self._build_client()
        try:
            resp = await client.get("/api/2/json/cluster/resources")
            resp.raise_for_status()
            payload: dict[str, Any] = resp.json()
            items = payload.get("data", [])

            for item in items:
                rtype = item.get("type")
                status_raw = str(item.get("status", "unknown")).lower()
                is_online = status_raw in ("online", "running")
                status = "online" if is_online else "offline"

                if rtype == "node":
                    host = item.get("node") or item.get("id", "pve-node")
                    result.nodes.append(
                        DiscoveredNode(
                            hostname=host,
                            node_type="hypervisor",
                            os_guess="Proxmox VE",
                            is_online=is_online,
                            status=status,
                        )
                    )
                elif rtype in ("qemu", "lxc"):
                    guest_type = "vm" if rtype == "qemu" else "lxc"
                    parent_host = item.get("node")
                    vmid = item.get("vmid")
                    name = item.get("name") or f"{guest_type}-{vmid}"
                    result.nodes.append(
                        DiscoveredNode(
                            hostname=name,
                            node_type=guest_type,
                            parent_hostname=parent_host,
                            os_guess=f"Proxmox {guest_type.upper()} (ID {vmid})" if vmid else None,
                            is_online=is_online,
                            status=status,
                        )
                    )
                    if parent_host:
                        result.links.append(
                            DiscoveredLink(
                                source_hostname=parent_host,
                                target_hostname=name,
                                link_type="virtual_bridge",
                                port_label="vmbr0",
                                speed_label="10GbE",
                            )
                        )
        except Exception as exc:
            logger.warning("Proxmox collector error: %s", exc)
            result.warnings.append(str(exc))
        finally:
            if owns_client:
                await client.aclose()

        return result
