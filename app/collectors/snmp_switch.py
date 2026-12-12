from __future__ import annotations

import logging
from typing import Awaitable, Callable

from app.collectors.base import (
    BaseCollector,
    DiscoveredInterface,
    DiscoveredLink,
    DiscoveredNode,
    DiscoveryResult,
    lookup_oui,
    normalize_mac,
)
from app.config import Settings, get_settings

logger = logging.getLogger(__name__)

OID_IF_DESCR = "1.3.6.1.2.1.2.2.1.2"
OID_DOT1D_BASE_PORT_IFINDEX = "1.3.6.1.2.1.17.1.4.1.2"
OID_DOT1Q_TP_FDB_PORT = "1.3.6.1.2.1.17.7.1.2.2.1.2"

WalkFn = Callable[[str], Awaitable[list[tuple[str, str]]]]


def _parse_qbridge_oid(oid: str) -> tuple[int, str] | None:
    """Parse dot1qTpFdbPort suffix `<vlan>.<m1>.<m2>.<m3>.<m4>.<m5>.<m6>`."""
    prefix = OID_DOT1Q_TP_FDB_PORT + "."
    if not oid.startswith(prefix):
        return None
    parts = oid[len(prefix) :].split(".")
    if len(parts) < 7:
        return None
    try:
        vlan_tag = int(parts[0])
        mac_octets = [int(x) for x in parts[1:7]]
    except ValueError:
        return None
    mac = ":".join(f"{o:02X}" for o in mac_octets)
    return vlan_tag, mac


class SnmpSwitchCollector(BaseCollector):
    name = "snmp_switch"

    def __init__(
        self,
        settings: Settings | None = None,
        walk_fn: WalkFn | None = None,
        switch_hostname: str = "core-sw-24p",
    ) -> None:
        self.settings = settings or get_settings()
        self._walk_fn = walk_fn
        self.switch_hostname = switch_hostname

    def is_enabled(self) -> bool:
        return bool(self.settings.snmp_enabled and self.settings.snmp_host)

    async def _snmp_walk(self, oid: str) -> list[tuple[str, str]]:
        if self._walk_fn is not None:
            return await self._walk_fn(oid)

        from pysnmp.hlapi.v3arch.asyncio import (
            CommunityData,
            ContextData,
            ObjectIdentity,
            ObjectType,
            SnmpEngine,
            UdpTransportTarget,
            walk_cmd,
        )

        rows: list[tuple[str, str]] = []
        engine = SnmpEngine()
        try:
            target = await UdpTransportTarget.create(
                (self.settings.snmp_host, self.settings.snmp_port),
                timeout=3.0,
                retries=1,
            )
            async for error_indication, error_status, _, var_binds in walk_cmd(
                engine,
                CommunityData(self.settings.snmp_community, mpModel=1),
                target,
                ContextData(),
                ObjectType(ObjectIdentity(oid)),
                lexicographicMode=False,
            ):
                if error_indication or error_status:
                    break
                for var_bind in var_binds:
                    rows.append((str(var_bind[0]), str(var_bind[1])))
        finally:
            engine.close_dispatcher()
        return rows

    async def collect(self) -> DiscoveryResult:
        result = DiscoveryResult(source=self.name)
        if not self.is_enabled() and self._walk_fn is None:
            return result

        try:
            if_descr_rows = await self._snmp_walk(OID_IF_DESCR)
            bridge_port_rows = await self._snmp_walk(OID_DOT1D_BASE_PORT_IFINDEX)
            fdb_rows = await self._snmp_walk(OID_DOT1Q_TP_FDB_PORT)

            if_names: dict[int, str] = {}
            for oid, val in if_descr_rows:
                idx_str = oid.rsplit(".", 1)[-1]
                if idx_str.isdigit():
                    if_names[int(idx_str)] = val

            bridge_to_if: dict[int, int] = {}
            for oid, val in bridge_port_rows:
                bp_str = oid.rsplit(".", 1)[-1]
                if bp_str.isdigit() and str(val).isdigit():
                    bridge_to_if[int(bp_str)] = int(val)

            seen_macs: set[str] = set()
            for oid, val in fdb_rows:
                parsed = _parse_qbridge_oid(oid)
                if not parsed or not str(val).isdigit():
                    continue
                _, mac = parsed
                mac = normalize_mac(mac)
                if mac in seen_macs:
                    continue
                seen_macs.add(mac)

                bridge_port = int(val)
                if_idx = bridge_to_if.get(bridge_port, bridge_port)
                port_name = if_names.get(if_idx, f"port-{bridge_port}")

                result.nodes.append(
                    DiscoveredNode(
                        hostname=f"mac-{mac.replace(':', '').lower()[-6:]}",
                        node_type="client",
                        vendor_oui=lookup_oui(mac),
                        interfaces=[
                            DiscoveredInterface(
                                mac_address=mac,
                                switch_port=port_name,
                            )
                        ],
                    )
                )
                result.links.append(
                    DiscoveredLink(
                        source_hostname=self.switch_hostname,
                        target_mac=mac,
                        link_type="ethernet",
                        port_label=port_name,
                    )
                )
        except Exception as exc:
            logger.warning("SNMP switch collector error: %s", exc)
            result.warnings.append(str(exc))

        return result
