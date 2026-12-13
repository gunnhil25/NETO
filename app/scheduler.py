from __future__ import annotations

import ipaddress
import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Optional
from urllib.parse import urlparse

import httpx
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.collector_settings import build_draft_settings, load_effective_settings
from app.collectors.base import (
    DiscoveredLink,
    DiscoveredNode,
    DiscoveryResult,
    is_locally_administered_mac,
    normalize_mac,
)
from app.collectors.docker_host import DockerHostCollector
from app.collectors.latency_prober import LatencyProber
from app.collectors.opnsense import OPNsenseCollector
from app.collectors.proxmox import ProxmoxCollector
from app.collectors.reverse_proxy import ReverseProxyCollector
from app.collectors.service_prober import AsyncServiceProber
from app.collectors.snmp_switch import SnmpSwitchCollector
from app.collectors.subnet_scanner import SubnetScannerCollector
from app.collectors.unifi import UniFiCollector
from app.config import Settings, get_settings
from app.database import AsyncSessionLocal
from app.models import (
    Container,
    Event,
    Interface,
    IpAddress,
    Link,
    Node,
    ProxyRoute,
    Service,
    Vlan,
)

logger = logging.getLogger(__name__)

_scheduler: Optional[AsyncIOScheduler] = None
_last_run_summary: dict[str, Any] = {"status": "idle", "last_run_at": None}


def _status_from_settings(settings: Settings) -> dict[str, Any]:
    return {
        "scheduler_enabled": settings.discovery_enabled,
        "interval_minutes": settings.discovery_interval_minutes,
        "collectors": {
            "opnsense": OPNsenseCollector(settings).is_enabled(),
            "proxmox": ProxmoxCollector(settings).is_enabled(),
            "snmp_switch": SnmpSwitchCollector(settings).is_enabled(),
            "unifi": UniFiCollector(settings).is_enabled(),
            "reverse_proxy": ReverseProxyCollector(settings).is_enabled(),
            "docker_host": DockerHostCollector(settings).is_enabled(),
            "subnet_scanner": SubnetScannerCollector(settings).is_enabled(),
            "service_prober": AsyncServiceProber(settings).is_enabled(),
            "latency_prober": LatencyProber(settings).is_enabled(),
            "alerts": bool(settings.webhook_url),
        },
        "subnet_scan_cidrs": settings.subnet_scan_cidr_list,
        **_last_run_summary,
    }


def get_discovery_status() -> dict[str, Any]:
    return _status_from_settings(get_settings())


async def get_discovery_status_async(db: AsyncSession) -> dict[str, Any]:
    settings = await load_effective_settings(db)
    return _status_from_settings(settings)


async def _scheduled_job() -> None:
    async with AsyncSessionLocal() as db:
        await run_discovery_cycle(db)


def start_scheduler() -> None:
    global _scheduler
    settings = get_settings()
    if not settings.discovery_enabled or _scheduler is not None:
        return
    _scheduler = AsyncIOScheduler()
    _scheduler.add_job(
        _scheduled_job,
        "interval",
        minutes=settings.discovery_interval_minutes,
        id="neto_discovery",
        replace_existing=True,
    )
    _scheduler.start()
    logger.info(
        "Discovery scheduler started (interval=%sm)", settings.discovery_interval_minutes
    )


def stop_scheduler() -> None:
    global _scheduler
    if _scheduler is not None:
        _scheduler.shutdown(wait=False)
        _scheduler = None


async def _send_webhook(webhook_url: str, events: list[Event]) -> None:
    if not webhook_url or not events:
        return
    lines = [f"[{e.event_type}] {e.details_json}" for e in events[:10]]
    payload = {"content": "NETO Drift Alert:\n" + "\n".join(lines), "events": lines}
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            await client.post(webhook_url, json=payload)
    except Exception as exc:
        logger.debug("Webhook dispatch failed: %s", exc)


async def run_discovery_cycle(
    db: AsyncSession, subnet_cidrs: list[str] | None = None
) -> dict[str, Any]:
    global _last_run_summary
    settings = await load_effective_settings(db)
    now = datetime.now(timezone.utc)

    collectors = [
        ProxmoxCollector(settings),
        OPNsenseCollector(settings),
        SnmpSwitchCollector(settings),
        UniFiCollector(settings),
        ReverseProxyCollector(settings),
        DockerHostCollector(settings),
        SubnetScannerCollector(settings, cidrs_override=subnet_cidrs),
    ]
    results: list[DiscoveryResult] = []
    for col in collectors:
        if col.is_enabled():
            results.append(await col.collect())

    nodes_upserted = 0
    links_upserted = 0
    services_upserted = 0
    drift_events: list[Event] = []
    warnings: list[str] = []

    for res in results:
        warnings.extend(res.warnings)
        n_count, l_count, evs = await reconcile_result(db, res, now)
        nodes_upserted += n_count
        links_upserted += l_count
        drift_events.extend(evs)

    # Run service prober against active IPs
    prober = AsyncServiceProber(settings)
    if prober.is_enabled() and results:
        active_ips_res = await db.execute(
            select(IpAddress.ip_address).where(IpAddress.is_online.is_(True))
        )
        prober.target_ips = [str(row[0]) for row in active_ips_res.all()]
        if prober.target_ips:
            probe_res = await prober.collect()
            svc_count, svc_evs = await reconcile_services(db, probe_res, now)
            services_upserted = svc_count
            drift_events.extend(svc_evs)

    # Probe core link latencies
    lat_prober = LatencyProber(settings)
    if lat_prober.is_enabled() and results:
        await lat_prober.probe_core_links(db)

    await db.commit()
    await _send_webhook(settings.webhook_url, drift_events)

    summary = {
        "status": "completed",
        "last_run_at": now.isoformat(),
        "sources_run": [r.source for r in results],
        "nodes_upserted": nodes_upserted,
        "links_upserted": links_upserted,
        "services_upserted": services_upserted,
        "drift_events": len(drift_events),
        "warnings": warnings,
    }
    _last_run_summary = summary
    return summary


async def test_collector_connection(
    db: AsyncSession,
    collector_name: str,
    enabled: Optional[bool] = None,
    draft_config: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    effective = await load_effective_settings(db)
    test_settings = build_draft_settings(effective, collector_name, True, draft_config)

    if collector_name == "alerts":
        url = test_settings.webhook_url
        if not url:
            return {
                "ok": False,
                "summary": "Enter a Webhook URL to test drift alerts.",
                "nodes_found": 0,
                "links_found": 0,
                "warnings": ["Webhook URL is empty"],
            }
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                resp = await client.post(
                    url, json={"content": "NETO Webhook Test: connection OK"}
                )
                resp.raise_for_status()
            return {
                "ok": True,
                "summary": f"Webhook test succeeded (HTTP {resp.status_code}).",
                "nodes_found": 0,
                "links_found": 0,
                "warnings": [],
            }
        except Exception as exc:
            return {
                "ok": False,
                "summary": f"Webhook test failed: {exc}",
                "nodes_found": 0,
                "links_found": 0,
                "warnings": [str(exc)],
            }

    collector_map = {
        "opnsense": OPNsenseCollector(test_settings),
        "proxmox": ProxmoxCollector(test_settings),
        "snmp_switch": SnmpSwitchCollector(test_settings),
        "unifi": UniFiCollector(test_settings),
        "reverse_proxy": ReverseProxyCollector(test_settings),
        "docker_host": DockerHostCollector(test_settings),
        "subnet_scanner": SubnetScannerCollector(test_settings),
    }
    col = collector_map.get(collector_name)
    if col is None:
        raise ValueError(f"Unknown collector: {collector_name}")
    if not col.is_enabled():
        return {
            "ok": False,
            "summary": "Missing required connection fields for this collector.",
            "nodes_found": 0,
            "links_found": 0,
            "warnings": ["Required URL/host/credentials/CIDRs are not filled in."],
        }

    res = await col.collect()
    ok = len(res.warnings) == 0
    total_items = (
        len(res.nodes) + len(res.links) + len(res.proxy_routes) + len(res.containers)
    )
    summary = (
        f"Connected cleanly! Discovered {len(res.nodes)} node(s), {len(res.links)} link(s), "
        f"{len(res.proxy_routes)} route(s), {len(res.containers)} container(s)."
        if ok
        else f"Connection returned {len(res.warnings)} warning(s): {res.warnings[0]}"
    )
    if ok and total_items == 0:
        summary = "Connected cleanly (0 items returned from upstream)."
    return {
        "ok": ok,
        "summary": summary,
        "nodes_found": len(res.nodes),
        "links_found": len(res.links),
        "warnings": res.warnings,
    }


async def reconcile_result(
    db: AsyncSession, res: DiscoveryResult, now: datetime
) -> tuple[int, int, list[Event]]:
    vlans_res = await db.execute(select(Vlan))
    vlan_by_tag = {v.vlan_tag: v for v in vlans_res.scalars().all()}
    for dvlan in res.vlans:
        if dvlan.vlan_tag not in vlan_by_tag:
            v_obj = Vlan(
                vlan_tag=dvlan.vlan_tag,
                name=dvlan.name,
                cidr=dvlan.cidr,
                gateway_ip=dvlan.gateway_ip,
                color_hex=dvlan.color_hex,
            )
            db.add(v_obj)
            await db.flush()
            vlan_by_tag[v_obj.vlan_tag] = v_obj

    ifaces_res = await db.execute(
        select(Interface).options(selectinload(Interface.ip_addresses))
    )
    iface_by_mac = {normalize_mac(i.mac_address): i for i in ifaces_res.scalars().all()}
    nodes_res = await db.execute(select(Node))
    node_by_id = {n.id: n for n in nodes_res.scalars().all()}
    node_by_hostname = {n.hostname.lower(): n for n in node_by_id.values()}

    # Index static IP -> MAC and IP -> node_id for merge & collision detection
    static_ip_owner: dict[str, tuple[str, int]] = {}
    ip_to_node_id: dict[str, int] = {}
    for ifc in iface_by_mac.values():
        for ip_obj in ifc.ip_addresses:
            ip_str = str(ip_obj.ip_address)
            ip_to_node_id[ip_str] = ifc.node_id
            if ip_obj.allocation_type == "static":
                static_ip_owner[ip_str] = (
                    normalize_mac(ifc.mac_address),
                    ifc.node_id,
                )

    events: list[Event] = []
    # Auto-create OPNsense router node if OPNsense discovery ran
    if res.source == "opnsense" and "opnsense" not in node_by_hostname and res.nodes:
        gw_node = Node(
            hostname="opnsense",
            custom_label="OPNsense Gateway",
            node_type="router",
            vendor_oui="OPNsense",
            os_guess="OPNsense (FreeBSD)",
            canvas_x=540.0,
            canvas_y=90.0,
            is_online=True,
            status="online",
            trust_status="trusted",
            first_seen=now,
            last_seen=now,
        )
        db.add(gw_node)
        await db.flush()
        node_by_id[gw_node.id] = gw_node
        node_by_hostname["opnsense"] = gw_node

    nodes_count = 0
    for dnode in res.nodes:
        node = await _upsert_node(
            db,
            dnode,
            now,
            iface_by_mac,
            ip_to_node_id,
            node_by_id,
            node_by_hostname,
            vlan_by_tag,
            static_ip_owner,
            events,
        )
        nodes_count += 1
        node_by_id[node.id] = node
        node_by_hostname[node.hostname.lower()] = node

    for dnode in res.nodes:
        if dnode.parent_hostname:
            child = node_by_hostname.get(dnode.hostname.lower())
            parent = node_by_hostname.get(dnode.parent_hostname.lower())
            if child and parent and child.parent_node_id != parent.id:
                child.parent_node_id = parent.id

    links_count = 0
    for dlink in res.links:
        if await _upsert_link(db, dlink, now, iface_by_mac, node_by_hostname, node_by_id):
            links_count += 1

    # Reconcile containers
    for dcont in res.containers:
        host_node = node_by_hostname.get(dcont.node_hostname.lower())
        if not host_node:
            continue
        existing_c = await db.execute(
            select(Container).where(
                Container.node_id == host_node.id,
                Container.container_id == dcont.container_id,
            )
        )
        c_obj = existing_c.scalar_one_or_none()
        if c_obj is None:
            db.add(
                Container(
                    node_id=host_node.id,
                    container_id=dcont.container_id,
                    name=dcont.name,
                    image=dcont.image,
                    status=dcont.status,
                    ports_json=dcont.ports,
                    compose_project=dcont.compose_project,
                    last_seen=now,
                )
            )
        else:
            c_obj.name = dcont.name
            c_obj.image = dcont.image
            c_obj.status = dcont.status
            c_obj.ports_json = dcont.ports
            c_obj.compose_project = dcont.compose_project
            c_obj.last_seen = now

    # Reconcile proxy routes by matching target IP against known IpAddress rows
    if res.proxy_routes:
        ips_res = await db.execute(
            select(IpAddress).options(
                selectinload(IpAddress.interface), selectinload(IpAddress.services)
            )
        )
        ip_map = {str(ip.ip_address): ip for ip in ips_res.scalars().all()}
        for droute in res.proxy_routes:
            parsed = urlparse(droute.target_url)
            target_host = parsed.hostname or ""
            target_port = parsed.port
            ip_obj = ip_map.get(target_host)
            if not ip_obj or not ip_obj.interface:
                continue
            matched_svc = next(
                (s for s in ip_obj.services if target_port and s.port == target_port),
                None,
            )
            existing_r = await db.execute(
                select(ProxyRoute).where(
                    ProxyRoute.node_id == ip_obj.interface.node_id,
                    ProxyRoute.domain == droute.domain,
                )
            )
            r_obj = existing_r.scalar_one_or_none()
            if r_obj is None:
                db.add(
                    ProxyRoute(
                        service_id=matched_svc.id if matched_svc else None,
                        node_id=ip_obj.interface.node_id,
                        domain=droute.domain,
                        target_url=droute.target_url,
                        provider=droute.provider,
                        is_external=droute.is_external,
                        tls_enabled=droute.tls_enabled,
                    )
                )
            else:
                r_obj.target_url = droute.target_url
                r_obj.provider = droute.provider
                r_obj.service_id = matched_svc.id if matched_svc else r_obj.service_id

    return nodes_count, links_count, events


def _tier_coordinates(node_type: str, node_by_id: dict[int, Node]) -> tuple[float, float]:
    tier_y = {
        "router": 90.0,
        "switch": 270.0,
        "ap": 270.0,
        "hypervisor": 270.0,
        "server": 270.0,
        "vm": 470.0,
        "lxc": 470.0,
        "client": 650.0,
        "iot": 650.0,
    }.get(node_type, 650.0)
    same_tier = sum(1 for n in node_by_id.values() if abs(n.canvas_y - tier_y) < 50.0)
    col = same_tier % 6
    row_offset = (same_tier // 6) * 115.0
    return 180.0 + col * 230.0, tier_y + row_offset


def _match_vlan_for_ip(
    ip_str: str, vlan_tag: Optional[int], vlan_by_tag: dict[int, Vlan]
) -> Optional[int]:
    if vlan_tag is not None and vlan_tag in vlan_by_tag:
        return vlan_by_tag[vlan_tag].id
    try:
        ip_addr = ipaddress.ip_address(ip_str)
        for v in vlan_by_tag.values():
            try:
                if ip_addr in ipaddress.ip_network(v.cidr, strict=False):
                    return v.id
            except ValueError:
                continue
    except ValueError:
        pass
    return None


async def _upsert_node(
    db: AsyncSession,
    dnode: DiscoveredNode,
    now: datetime,
    iface_by_mac: dict[str, Interface],
    ip_to_node_id: dict[str, int],
    node_by_id: dict[int, Node],
    node_by_hostname: dict[str, Node],
    vlan_by_tag: dict[int, Vlan],
    static_ip_owner: dict[str, tuple[str, int]],
    events: list[Event],
) -> Node:
    node: Optional[Node] = None
    for diface in dnode.interfaces:
        if diface.mac_address:
            mac = normalize_mac(diface.mac_address)
            if mac in iface_by_mac:
                node = node_by_id.get(iface_by_mac[mac].node_id)
                break
        for dip in diface.ip_addresses:
            if dip.ip_address in ip_to_node_id:
                node = node_by_id.get(ip_to_node_id[dip.ip_address])
                break
        if node is not None:
            break

    if node is None:
        node = node_by_hostname.get(dnode.hostname.lower())

    real_macs = [i.mac_address for i in dnode.interfaces if i.mac_address]
    any_randomized = any(is_locally_administered_mac(m) for m in real_macs)

    if node is None:
        canvas_x, canvas_y = _tier_coordinates(dnode.node_type, node_by_id)
        if any_randomized:
            trust = "ephemeral"
        elif dnode.node_type != "client":
            trust = "trusted"
        else:
            trust = "unknown"
        node = Node(
            hostname=dnode.hostname,
            node_type=dnode.node_type,
            vendor_oui=dnode.vendor_oui,
            os_guess=dnode.os_guess,
            canvas_x=canvas_x,
            canvas_y=canvas_y,
            is_online=dnode.is_online,
            status=dnode.status,
            trust_status=trust,
            first_seen=now,
            last_seen=now,
        )
        db.add(node)
        await db.flush()
        ev_type = "rogue_device" if (trust == "unknown") else "new_device"
        ev = Event(
            event_type=ev_type,
            node_id=node.id,
            details_json={
                "hostname": node.hostname,
                "node_type": node.node_type,
                "randomized_mac": any_randomized,
            },
            created_at=now,
        )
        db.add(ev)
        events.append(ev)
    else:
        if node.is_online and not dnode.is_online:
            ev = Event(
                event_type="node_offline",
                node_id=node.id,
                details_json={"hostname": node.hostname},
                created_at=now,
            )
            db.add(ev)
            events.append(ev)
        node.is_online = dnode.is_online
        node.status = dnode.status
        node.last_seen = now
        # Upgrade placeholder host-x-x-x-x hostname if collector gives a real one
        if node.hostname.startswith("host-") and not dnode.hostname.startswith("host-"):
            node_by_hostname.pop(node.hostname.lower(), None)
            node.hostname = dnode.hostname
        if node.node_type == "client" and dnode.node_type != "client":
            node.node_type = dnode.node_type
            if node.trust_status == "unknown":
                node.trust_status = "trusted"
        if dnode.vendor_oui and not node.vendor_oui:
            node.vendor_oui = dnode.vendor_oui
        if dnode.os_guess and (not node.os_guess or node.os_guess.startswith("Proxmox ")):
            node.os_guess = dnode.os_guess

    for diface in dnode.interfaces:
        raw_mac = diface.mac_address
        if not raw_mac:
            # No MAC from collector (e.g. Proxmox /network): reuse node's existing interface or synthesize from IP
            existing_node_ifc = next(
                (i for i in iface_by_mac.values() if i.node_id == node.id), None
            )
            if existing_node_ifc is not None:
                mac = normalize_mac(existing_node_ifc.mac_address)
            elif diface.ip_addresses:
                octs = [int(p) for p in diface.ip_addresses[0].ip_address.split(".") if p.isdigit()]
                mac = (
                    f"00:00:{octs[0]:02X}:{octs[1]:02X}:{octs[2]:02X}:{octs[3]:02X}"
                    if len(octs) == 4
                    else f"00:00:00:00:00:{node.id:02X}"
                )
            else:
                continue
        else:
            mac = normalize_mac(raw_mac)

        is_rand = is_locally_administered_mac(mac) if raw_mac else False
        iface = iface_by_mac.get(mac)
        existing_ips: dict[str, IpAddress] = {}
        if iface is None:
            iface = Interface(
                node_id=node.id,
                mac_address=mac,
                interface_name=diface.interface_name,
                switch_port=diface.switch_port,
                ap_bssid=diface.ap_bssid,
                ssid=diface.ssid,
                rssi=diface.rssi,
                is_randomized_mac=is_rand,
                is_online=True,
                first_seen=now,
                last_seen=now,
            )
            db.add(iface)
            await db.flush()
            iface_by_mac[mac] = iface
        else:
            iface.last_seen = now
            iface.is_online = True
            iface.is_randomized_mac = is_rand
            if diface.interface_name:
                iface.interface_name = diface.interface_name
            if diface.switch_port:
                iface.switch_port = diface.switch_port
            if diface.ap_bssid:
                iface.ap_bssid = diface.ap_bssid
            if diface.ssid:
                iface.ssid = diface.ssid
            if diface.rssi is not None:
                iface.rssi = diface.rssi
            existing_ips = {str(ip.ip_address): ip for ip in iface.ip_addresses}
        for dip in diface.ip_addresses:
            vlan_id = _match_vlan_for_ip(dip.ip_address, dip.vlan_tag, vlan_by_tag)
            ip_to_node_id[dip.ip_address] = node.id

            # Drift check: static IP claimed by another MAC
            owner = static_ip_owner.get(dip.ip_address)
            if owner and owner[0] != mac:
                ev = Event(
                    event_type="mac_ip_conflict",
                    node_id=node.id,
                    details_json={
                        "ip": dip.ip_address,
                        "expected_mac": owner[0],
                        "claiming_mac": mac,
                    },
                    created_at=now,
                )
                db.add(ev)
                events.append(ev)

            ip_obj = existing_ips.get(dip.ip_address)
            if ip_obj is None:
                if existing_ips:
                    old_obj = next(iter(existing_ips.values()))
                    if vlan_id is not None and old_obj.vlan_id is not None and old_obj.vlan_id != vlan_id:
                        ev_hop = Event(
                            event_type="vlan_hop",
                            node_id=node.id,
                            details_json={
                                "mac": mac,
                                "old_vlan_id": old_obj.vlan_id,
                                "new_vlan_id": vlan_id,
                                "new_ip": dip.ip_address,
                            },
                            created_at=now,
                        )
                        db.add(ev_hop)
                        events.append(ev_hop)
                    else:
                        ev_ip = Event(
                            event_type="ip_change",
                            node_id=node.id,
                            details_json={
                                "old_ip": str(old_obj.ip_address),
                                "new_ip": dip.ip_address,
                            },
                            created_at=now,
                        )
                        db.add(ev_ip)
                        events.append(ev_ip)
                ip_obj = IpAddress(
                    interface_id=iface.id,
                    vlan_id=vlan_id,
                    ip_address=dip.ip_address,
                    allocation_type=dip.allocation_type,
                    dns_name=dip.dns_name,
                    is_online=True,
                    first_seen=now,
                    last_seen=now,
                )
                db.add(ip_obj)
                await db.flush()
                existing_ips[dip.ip_address] = ip_obj
            else:
                ip_obj.last_seen = now
                ip_obj.is_online = True
                if vlan_id is not None and ip_obj.vlan_id is not None and ip_obj.vlan_id != vlan_id:
                    ev_hop = Event(
                        event_type="vlan_hop",
                        node_id=node.id,
                        details_json={
                            "ip": dip.ip_address,
                            "old_vlan_id": ip_obj.vlan_id,
                            "new_vlan_id": vlan_id,
                        },
                        created_at=now,
                    )
                    db.add(ev_hop)
                    events.append(ev_hop)
                    ip_obj.vlan_id = vlan_id
                elif vlan_id is not None:
                    ip_obj.vlan_id = vlan_id
                if dip.dns_name:
                    ip_obj.dns_name = dip.dns_name

    return node


async def _upsert_link(
    db: AsyncSession,
    dlink: DiscoveredLink,
    now: datetime,
    iface_by_mac: dict[str, Interface],
    node_by_hostname: dict[str, Node],
    node_by_id: dict[int, Node],
) -> bool:
    src_id = None
    dst_id = None
    if dlink.source_hostname and dlink.source_hostname.lower() in node_by_hostname:
        src_id = node_by_hostname[dlink.source_hostname.lower()].id
    elif dlink.source_mac and normalize_mac(dlink.source_mac) in iface_by_mac:
        src_id = iface_by_mac[normalize_mac(dlink.source_mac)].node_id

    if dlink.target_hostname and dlink.target_hostname.lower() in node_by_hostname:
        dst_id = node_by_hostname[dlink.target_hostname.lower()].id
    elif dlink.target_mac and normalize_mac(dlink.target_mac) in iface_by_mac:
        dst_id = iface_by_mac[normalize_mac(dlink.target_mac)].node_id

    if not src_id or not dst_id or src_id == dst_id:
        return False

    # Skip generic router->guest link if guest already lives under a hypervisor
    src_node = node_by_id.get(src_id)
    dst_node = node_by_id.get(dst_id)
    if (
        src_node
        and src_node.node_type == "router"
        and dst_node
        and dst_node.parent_node_id is not None
        and dlink.link_type == "ethernet"
    ):
        return False

    res = await db.execute(
        select(Link).where(
            Link.source_node_id == src_id,
            Link.target_node_id == dst_id,
            Link.link_type == dlink.link_type,
        )
    )
    link = res.scalar_one_or_none()
    if link is None:
        link = Link(
            source_node_id=src_id,
            target_node_id=dst_id,
            link_type=dlink.link_type,
            port_label=dlink.port_label,
            speed_label=dlink.speed_label,
            is_online=True,
            first_seen=now,
            last_seen=now,
        )
        db.add(link)
    else:
        link.last_seen = now
        link.is_online = True
        if dlink.port_label:
            link.port_label = dlink.port_label
        if dlink.speed_label:
            link.speed_label = dlink.speed_label
    return True


async def reconcile_services(
    db: AsyncSession, probe_res: DiscoveryResult, now: datetime
) -> tuple[int, list[Event]]:
    ips_res = await db.execute(
        select(IpAddress).options(
            selectinload(IpAddress.interface).selectinload(Interface.node),
            selectinload(IpAddress.services),
        )
    )
    ip_objs = list(ips_res.scalars().all())
    by_ip: dict[str, IpAddress] = {str(ip.ip_address): ip for ip in ip_objs}

    events: list[Event] = []
    count = 0
    for dsvc in probe_res.services:
        ip_obj = by_ip.get(dsvc.ip_address)
        if not ip_obj:
            continue
        owner_node = ip_obj.interface.node if ip_obj.interface else None
        if owner_node is not None:
            title_l = (dsvc.http_title or "").lower()
            if dsvc.port == 8006 or "proxmox" in title_l:
                if owner_node.node_type == "client":
                    owner_node.node_type = "hypervisor"
                owner_node.os_guess = owner_node.os_guess or "Proxmox VE"
            elif "opnsense" in title_l or "pfsense" in title_l:
                if owner_node.node_type == "client":
                    owner_node.node_type = "router"
                owner_node.os_guess = owner_node.os_guess or "OPNsense (FreeBSD)"
            elif "truenas" in title_l or "synology" in title_l or dsvc.port == 445:
                if owner_node.node_type == "client":
                    owner_node.node_type = "server"
            elif "home assistant" in title_l or dsvc.port == 8123:
                if owner_node.node_type == "client":
                    owner_node.node_type = "server"
                owner_node.os_guess = owner_node.os_guess or "Home Assistant OS"
            elif "esphome" in title_l:
                if owner_node.node_type == "client":
                    owner_node.node_type = "iot"
            elif dsvc.port == 3389 and not owner_node.os_guess:
                owner_node.os_guess = "Windows"
        existing = next(
            (s for s in ip_obj.services if s.port == dsvc.port and s.protocol == dsvc.protocol),
            None,
        )
        expires_at = dsvc.tls_expires_at if isinstance(dsvc.tls_expires_at, datetime) else None

        if existing is None:
            db.add(
                Service(
                    ip_address_id=ip_obj.id,
                    port=dsvc.port,
                    protocol=dsvc.protocol,
                    service_name=dsvc.service_name,
                    http_title=dsvc.http_title,
                    tls_cn=dsvc.tls_cn,
                    tls_expires_at=expires_at,
                    url=dsvc.url,
                    is_online=True,
                    first_seen=now,
                    last_seen=now,
                )
            )
            ev = Event(
                event_type="port_opened",
                node_id=ip_obj.interface.node_id,
                details_json={
                    "ip": dsvc.ip_address,
                    "port": dsvc.port,
                    "service": dsvc.http_title or dsvc.service_name,
                },
                created_at=now,
            )
            db.add(ev)
            events.append(ev)
        else:
            existing.last_seen = now
            existing.is_online = True
            if dsvc.http_title:
                existing.http_title = dsvc.http_title
            if dsvc.tls_cn:
                existing.tls_cn = dsvc.tls_cn
            if expires_at is not None:
                existing.tls_expires_at = expires_at
            if dsvc.url:
                existing.url = dsvc.url

        if expires_at is not None and expires_at <= now + timedelta(days=14):
            ev_tls = Event(
                event_type="tls_expiring",
                node_id=ip_obj.interface.node_id,
                details_json={
                    "ip": dsvc.ip_address,
                    "port": dsvc.port,
                    "tls_cn": dsvc.tls_cn,
                    "expires_at": expires_at.isoformat(),
                },
                created_at=now,
            )
            db.add(ev_tls)
            events.append(ev_tls)

        count += 1
    return count, events
