from __future__ import annotations

import logging
from typing import Any

import httpx

from app.collectors.base import (
    BaseCollector,
    DiscoveredInterface,
    DiscoveredIP,
    DiscoveredLink,
    DiscoveredNode,
    DiscoveryResult,
    lookup_oui,
    normalize_mac,
)
from app.config import Settings, get_settings

logger = logging.getLogger(__name__)


class UniFiCollector(BaseCollector):
    name = "unifi"

    def __init__(
        self,
        settings: Settings | None = None,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self._client = client

    def is_enabled(self) -> bool:
        return bool(
            self.settings.unifi_enabled
            and self.settings.unifi_url
            and self.settings.unifi_username
            and self.settings.unifi_password
        )

    def _build_client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            base_url=self.settings.unifi_url.rstrip("/"),
            verify=self.settings.unifi_verify_ssl,
            timeout=10.0,
        )

    async def collect(self) -> DiscoveryResult:
        result = DiscoveryResult(source=self.name)
        if not self.is_enabled() and self._client is None:
            return result

        owns_client = self._client is None
        client = self._client or self._build_client()
        site = self.settings.unifi_site or "default"
        try:
            if owns_client:
                login_resp = await client.post(
                    "/api/login",
                    json={
                        "username": self.settings.unifi_username,
                        "password": self.settings.unifi_password,
                    },
                )
                login_resp.raise_for_status()

            dev_resp = await client.get(f"/api/s/{site}/stat/device")
            dev_resp.raise_for_status()
            devices: list[dict[str, Any]] = dev_resp.json().get("data", [])

            ap_mac_to_name: dict[str, str] = {}
            for dev in devices:
                raw_mac = dev.get("mac")
                if not raw_mac:
                    continue
                mac = normalize_mac(raw_mac)
                dtype = dev.get("type", "")
                node_type = "ap" if dtype == "uap" else "switch" if dtype == "usw" else "router"
                name = dev.get("name") or dev.get("hostname") or mac
                ap_mac_to_name[mac] = name
                ip = dev.get("ip")
                ips = [DiscoveredIP(ip_address=ip, allocation_type="static")] if ip else []
                result.nodes.append(
                    DiscoveredNode(
                        hostname=name,
                        node_type=node_type,
                        vendor_oui="Ubiquiti Inc.",
                        is_online=dev.get("state", 1) == 1,
                        status="online" if dev.get("state", 1) == 1 else "offline",
                        interfaces=[
                            DiscoveredInterface(
                                mac_address=mac,
                                interface_name="br0",
                                ip_addresses=ips,
                            )
                        ],
                    )
                )

            sta_resp = await client.get(f"/api/s/{site}/stat/sta")
            sta_resp.raise_for_status()
            stations: list[dict[str, Any]] = sta_resp.json().get("data", [])

            for sta in stations:
                raw_mac = sta.get("mac")
                if not raw_mac:
                    continue
                mac = normalize_mac(raw_mac)
                ap_mac = normalize_mac(sta["ap_mac"]) if sta.get("ap_mac") else None
                ssid = sta.get("essid")
                rssi = sta.get("rssi")
                ip = sta.get("ip")
                hostname = (
                    sta.get("name")
                    or sta.get("hostname")
                    or f"wifi-{mac.replace(':', '').lower()[-6:]}"
                )
                is_wired = bool(sta.get("is_wired", False))

                ips = [DiscoveredIP(ip_address=ip, allocation_type="dhcp")] if ip else []
                result.nodes.append(
                    DiscoveredNode(
                        hostname=hostname,
                        node_type="client",
                        vendor_oui=sta.get("oui") or lookup_oui(mac),
                        is_online=True,
                        status="online",
                        interfaces=[
                            DiscoveredInterface(
                                mac_address=mac,
                                ap_bssid=ap_mac,
                                ssid=ssid,
                                rssi=rssi,
                                ip_addresses=ips,
                            )
                        ],
                    )
                )
                if not is_wired and ap_mac:
                    ap_name = ap_mac_to_name.get(ap_mac)
                    port_lbl = f"{ssid} ({rssi} dBm)" if ssid and rssi is not None else (ssid or "Wi-Fi")
                    result.links.append(
                        DiscoveredLink(
                            source_hostname=ap_name,
                            source_mac=ap_mac,
                            target_mac=mac,
                            link_type="wifi",
                            port_label=port_lbl,
                        )
                    )
        except Exception as exc:
            logger.warning("UniFi collector error: %s", exc)
            result.warnings.append(str(exc))
        finally:
            if owns_client:
                await client.aclose()

        return result
