from __future__ import annotations

from datetime import datetime, timedelta, timezone
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.collectors.base import is_locally_administered_mac
from app.models import (
    Annotation,
    Container,
    Event,
    FirewallRule,
    Interface,
    IpAddress,
    Link,
    LinkMetric,
    Node,
    ProxyRoute,
    Service,
    TopologySnapshot,
    Vlan,
    Zone,
)


async def _delete_all_tables(db: AsyncSession) -> None:
    await db.execute(delete(TopologySnapshot))
    await db.execute(delete(FirewallRule))
    await db.execute(delete(LinkMetric))
    await db.execute(delete(Container))
    await db.execute(delete(ProxyRoute))
    await db.execute(delete(Event))
    await db.execute(delete(Annotation))
    await db.execute(delete(Link))
    await db.execute(delete(Service))
    await db.execute(delete(IpAddress))
    await db.execute(delete(Interface))
    await db.execute(delete(Node))
    await db.execute(delete(Zone))
    await db.execute(delete(Vlan))
    await db.flush()


async def clear_all_data(db: AsyncSession) -> dict[str, int]:
    """Delete all topology, discovery, layout, and event data."""
    await _delete_all_tables(db)
    await db.commit()
    return {"cleared": 1}


async def seed_demo_data(db: AsyncSession, reset: bool = True) -> dict[str, int]:
    """Populate a realistic 5-VLAN homelab topology with all NETO features."""
    if reset:
        await _delete_all_tables(db)
    else:
        existing = await db.execute(select(Node.id).limit(1))
        if existing.scalar_one_or_none() is not None:
            return {"skipped": 1}

    now = datetime.now(timezone.utc)

    # 1. 5 VLANs
    vlans_data = [
        {
            "vlan_tag": 10,
            "name": "Management",
            "cidr": "10.10.10.0/24",
            "gateway_ip": "10.10.10.1",
            "color_hex": "#38bdf8",
        },
        {
            "vlan_tag": 20,
            "name": "Servers / Lab",
            "cidr": "10.10.20.0/24",
            "gateway_ip": "10.10.20.1",
            "color_hex": "#34d399",
        },
        {
            "vlan_tag": 30,
            "name": "Trusted LAN",
            "cidr": "10.10.30.0/24",
            "gateway_ip": "10.10.30.1",
            "color_hex": "#a78bfa",
        },
        {
            "vlan_tag": 40,
            "name": "IoT",
            "cidr": "10.10.40.0/24",
            "gateway_ip": "10.10.40.1",
            "color_hex": "#fbbf24",
        },
        {
            "vlan_tag": 60,
            "name": "Guest / DMZ",
            "cidr": "10.10.60.0/24",
            "gateway_ip": "10.10.60.1",
            "color_hex": "#f472b6",
        },
    ]
    vlan_by_tag: dict[int, Vlan] = {}
    for v in vlans_data:
        vlan = Vlan(**v)
        db.add(vlan)
        await db.flush()
        vlan_by_tag[v["vlan_tag"]] = vlan

    # 2. 4 Pre-arranged Zones
    z_rack = Zone(
        name="12U Network Rack",
        zone_type="rack",
        color_hex="#0ea5e9",
        canvas_x=560.0,
        canvas_y=210.0,
        width=520.0,
        height=320.0,
        z_index=0,
    )
    z_proxmox = Zone(
        name="Proxmox Cluster",
        zone_type="cluster",
        color_hex="#10b981",
        canvas_x=950.0,
        canvas_y=620.0,
        width=560.0,
        height=380.0,
        z_index=1,
    )
    z_study = Zone(
        name="Study Desk",
        zone_type="physical_room",
        color_hex="#8b5cf6",
        canvas_x=280.0,
        canvas_y=550.0,
        width=440.0,
        height=290.0,
        z_index=1,
    )
    z_iot = Zone(
        name="VLAN 40 — IoT",
        zone_type="vlan_group",
        color_hex="#f59e0b",
        canvas_x=300.0,
        canvas_y=900.0,
        width=460.0,
        height=200.0,
        z_index=1,
    )
    for z in (z_rack, z_proxmox, z_study, z_iot):
        db.add(z)
    await db.flush()

    async def add_node(
        hostname: str,
        node_type: str,
        x: float,
        y: float,
        *,
        custom_label: str | None = None,
        zone: Zone | None = None,
        parent: Node | None = None,
        vendor_oui: str | None = None,
        os_guess: str | None = None,
        notes: str | None = None,
        is_pinned: bool = True,
        is_online: bool = True,
        status: str = "online",
        trust_status: str = "trusted",
    ) -> Node:
        n = Node(
            hostname=hostname,
            custom_label=custom_label,
            node_type=node_type,
            zone_id=zone.id if zone else None,
            parent_node_id=parent.id if parent else None,
            vendor_oui=vendor_oui,
            os_guess=os_guess,
            notes=notes,
            canvas_x=x,
            canvas_y=y,
            is_pinned=is_pinned,
            is_online=is_online,
            status=status,
            trust_status=trust_status,
            first_seen=now - timedelta(days=14),
            last_seen=now if is_online else now - timedelta(hours=3),
        )
        db.add(n)
        await db.flush()
        return n

    async def add_iface(
        node: Node,
        mac: str,
        iface_name: str,
        ips: list[tuple[str, int, str, str | None]],
        *,
        switch_port: str | None = None,
        ap_bssid: str | None = None,
        ssid: str | None = None,
        rssi: int | None = None,
        is_online: bool = True,
    ) -> dict[str, IpAddress]:
        iface = Interface(
            node_id=node.id,
            mac_address=mac,
            interface_name=iface_name,
            switch_port=switch_port,
            ap_bssid=ap_bssid,
            ssid=ssid,
            rssi=rssi,
            is_randomized_mac=is_locally_administered_mac(mac),
            is_online=is_online,
            first_seen=now - timedelta(days=14),
            last_seen=now if is_online else now - timedelta(hours=3),
        )
        db.add(iface)
        await db.flush()
        ip_map: dict[str, IpAddress] = {}
        for ip_str, vlan_tag, alloc, dns_name in ips:
            ip_obj = IpAddress(
                interface_id=iface.id,
                vlan_id=vlan_by_tag[vlan_tag].id,
                ip_address=ip_str,
                allocation_type=alloc,
                dns_name=dns_name,
                is_online=is_online,
                first_seen=now - timedelta(days=14),
                last_seen=now if is_online else now - timedelta(hours=3),
            )
            db.add(ip_obj)
            await db.flush()
            ip_map[ip_str] = ip_obj
        return ip_map

    async def add_service(
        ip_obj: IpAddress,
        port: int,
        service_name: str,
        *,
        protocol: str = "tcp",
        http_title: str | None = None,
        tls_cn: str | None = None,
        tls_expires_days: int | None = None,
        url: str | None = None,
        is_online: bool = True,
    ) -> Service:
        svc = Service(
            ip_address_id=ip_obj.id,
            port=port,
            protocol=protocol,
            service_name=service_name,
            http_title=http_title,
            tls_cn=tls_cn,
            tls_expires_at=(
                now + timedelta(days=tls_expires_days)
                if tls_expires_days is not None
                else None
            ),
            url=url,
            is_online=is_online,
            first_seen=now - timedelta(days=14),
            last_seen=now,
        )
        db.add(svc)
        await db.flush()
        return svc

    # 3. Core Infrastructure & Hosts (17 nodes)
    opnsense = await add_node(
        "opnsense-gw",
        "router",
        540.0,
        110.0,
        custom_label="OPNsense Core GW",
        zone=z_rack,
        vendor_oui="PC Engines GmbH",
        os_guess="FreeBSD 14.1 (OPNsense 24.7)",
        notes="Primary WAN firewall + inter-VLAN router + Unbound DNS.",
    )
    ips_gw = await add_iface(
        opnsense,
        "00:0D:B9:48:1A:01",
        "igb0.10",
        [
            ("10.10.10.1", 10, "static", "gw.mgmt.home.arpa"),
            ("10.10.20.1", 20, "static", "gw.lab.home.arpa"),
            ("10.10.30.1", 30, "static", "gw.lan.home.arpa"),
            ("10.10.40.1", 40, "static", "gw.iot.home.arpa"),
            ("10.10.60.1", 60, "static", "gw.guest.home.arpa"),
        ],
    )
    svc_gw_https = await add_service(
        ips_gw["10.10.10.1"],
        443,
        "https",
        http_title="OPNsense | gw.mgmt.home.arpa",
        tls_cn="opnsense.home.arpa",
        tls_expires_days=82,
        url="https://10.10.10.1",
    )
    await add_service(ips_gw["10.10.10.1"], 53, "dns", protocol="udp")
    await add_service(ips_gw["10.10.10.1"], 22, "ssh")

    core_sw = await add_node(
        "core-sw-24p",
        "switch",
        540.0,
        290.0,
        custom_label="USW-Pro-24-PoE",
        zone=z_rack,
        vendor_oui="Ubiquiti Inc.",
        os_guess="UniFi SwitchOS",
        notes="24-port L2/L3 PoE+ core switch. 10G SFP+ trunk to pve-01 & truenas-01.",
    )
    ips_sw = await add_iface(
        core_sw,
        "74:83:C2:11:22:02",
        "eth0",
        [("10.10.10.2", 10, "static", "sw-core.mgmt.home.arpa")],
        switch_port="gi1",
    )
    await add_service(ips_sw["10.10.10.2"], 22, "ssh")

    truenas = await add_node(
        "truenas-01",
        "server",
        740.0,
        290.0,
        custom_label="TrueNAS SCALE",
        zone=z_rack,
        vendor_oui="Super Micro Computer",
        os_guess="Debian 12 (TrueNAS SCALE)",
        notes="64TB ZFS RAIDZ2 NAS providing NFS/iSCSI to Proxmox.",
    )
    ips_nas = await add_iface(
        truenas,
        "0C:C4:7A:90:10:05",
        "eno1",
        [
            ("10.10.20.5", 20, "static", "truenas.lab.home.arpa"),
            ("10.10.10.5", 10, "static", "truenas-ipmi.mgmt.home.arpa"),
        ],
        switch_port="sfp+2",
    )
    svc_nas_https = await add_service(
        ips_nas["10.10.20.5"],
        443,
        "https",
        http_title="TrueNAS SCALE - truenas-01",
        tls_cn="truenas.lab.home.arpa",
        tls_expires_days=6,  # Expiring soon for TLS Expiry Radar!
        url="https://10.10.20.5",
    )
    await add_service(ips_nas["10.10.20.5"], 445, "smb")
    await add_service(ips_nas["10.10.20.5"], 22, "ssh")

    ap_study = await add_node(
        "ap-study",
        "ap",
        280.0,
        450.0,
        custom_label="U6-Pro Study",
        zone=z_study,
        vendor_oui="Ubiquiti Inc.",
        os_guess="UniFi AP OS",
        notes="Ceiling AP serving Trusted LAN & Guest SSIDs.",
    )
    ips_ap_study = await add_iface(
        ap_study,
        "78:8A:20:AA:01:10",
        "br0",
        [("10.10.10.10", 10, "static", "ap-study.mgmt.home.arpa")],
        switch_port="gi4",
    )
    await add_service(ips_ap_study["10.10.10.10"], 22, "ssh")

    ap_living = await add_node(
        "ap-living-room",
        "ap",
        280.0,
        740.0,
        custom_label="U6-Lite Living",
        vendor_oui="Ubiquiti Inc.",
        os_guess="UniFi AP OS",
        notes="Downstairs AP covering IoT & Guest devices.",
    )
    await add_iface(
        ap_living,
        "78:8A:20:AA:01:11",
        "br0",
        [("10.10.10.11", 10, "static", "ap-living.mgmt.home.arpa")],
        switch_port="gi5",
    )

    pve01 = await add_node(
        "pve-01",
        "hypervisor",
        920.0,
        480.0,
        custom_label="Proxmox pve-01",
        zone=z_proxmox,
        vendor_oui="Dell Inc.",
        os_guess="Debian 12 (Proxmox VE 8.3)",
        notes="Primary 128GB RAM hypervisor hosting lab VMs and LXC containers.",
    )
    ips_pve = await add_iface(
        pve01,
        "EC:F4:BB:30:40:10",
        "vmbr0",
        [
            ("10.10.20.10", 20, "static", "pve-01.lab.home.arpa"),
            ("10.10.10.15", 10, "static", "pve-01-idrac.mgmt.home.arpa"),
        ],
        switch_port="sfp+1",
    )
    svc_pve = await add_service(
        ips_pve["10.10.20.10"],
        8006,
        "https",
        http_title="pve-01 - Proxmox Virtual Environment",
        tls_cn="pve-01.lab.home.arpa",
        tls_expires_days=180,
        url="https://10.10.20.10:8006",
    )
    await add_service(ips_pve["10.10.20.10"], 22, "ssh")

    traefik = await add_node(
        "reverse-proxy-lxc",
        "lxc",
        790.0,
        620.0,
        custom_label="Traefik Proxy (CT 101)",
        zone=z_proxmox,
        parent=pve01,
        vendor_oui="Proxmox Server Solutions",
        os_guess="Ubuntu 24.04 LXC",
    )
    ips_traefik = await add_iface(
        traefik,
        "BC:24:11:01:01:01",
        "eth0",
        [
            ("10.10.20.20", 20, "static", "proxy.lab.home.arpa"),
            ("10.10.60.20", 60, "static", "dmz-ingress.guest.home.arpa"),
        ],
    )
    svc_traefik = await add_service(
        ips_traefik["10.10.20.20"],
        443,
        "https",
        http_title="Traefik Dashboard",
        tls_cn="*.home.arpa",
        tls_expires_days=45,
        url="https://10.10.20.20",
    )
    await add_service(ips_traefik["10.10.20.20"], 80, "http", url="http://10.10.20.20")

    docker_vm = await add_node(
        "docker-host-vm",
        "vm",
        940.0,
        620.0,
        custom_label="Docker Apps (VM 200)",
        zone=z_proxmox,
        parent=pve01,
        vendor_oui="QEMU / KVM",
        os_guess="Ubuntu 24.04 LTS",
    )
    ips_docker = await add_iface(
        docker_vm,
        "52:54:00:20:00:21",
        "ens18",
        [("10.10.20.21", 20, "static", "apps.lab.home.arpa")],
    )
    await add_service(
        ips_docker["10.10.20.21"],
        9000,
        "http",
        http_title="Portainer CE",
        url="http://10.10.20.21:9000",
    )
    svc_neto = await add_service(
        ips_docker["10.10.20.21"],
        8000,
        "http",
        http_title="NETO Topology",
        url="http://10.10.20.21:8000",
    )

    pihole = await add_node(
        "pihole-lxc",
        "lxc",
        1090.0,
        620.0,
        custom_label="Pi-hole DNS (CT 102)",
        zone=z_proxmox,
        parent=pve01,
        vendor_oui="Proxmox Server Solutions",
        os_guess="Debian 12 LXC",
    )
    ips_pihole = await add_iface(
        pihole,
        "BC:24:11:01:02:02",
        "eth0",
        [("10.10.20.22", 20, "static", "dns.lab.home.arpa")],
    )
    await add_service(
        ips_pihole["10.10.20.22"],
        80,
        "http",
        http_title="Pi-hole Admin Console",
        url="http://10.10.20.22/admin",
    )
    await add_service(ips_pihole["10.10.20.22"], 53, "dns", protocol="udp")

    grafana = await add_node(
        "grafana-lxc",
        "lxc",
        860.0,
        740.0,
        custom_label="Grafana + Prom (CT 103)",
        zone=z_proxmox,
        parent=pve01,
        vendor_oui="Proxmox Server Solutions",
        os_guess="Debian 12 LXC",
    )
    ips_grafana = await add_iface(
        grafana,
        "BC:24:11:01:03:03",
        "eth0",
        [("10.10.20.23", 20, "static", "metrics.lab.home.arpa")],
    )
    svc_grafana = await add_service(
        ips_grafana["10.10.20.23"],
        3000,
        "http",
        http_title="Grafana - Homelab Observability",
        url="http://10.10.20.23:3000",
    )

    hass = await add_node(
        "homeassistant-vm",
        "vm",
        1030.0,
        740.0,
        custom_label="Home Assistant (VM 201)",
        zone=z_proxmox,
        parent=pve01,
        vendor_oui="QEMU / KVM",
        os_guess="Home Assistant OS",
        notes="Bridged to VLAN 20 and VLAN 40 IoT for mDNS discovery.",
    )
    ips_hass = await add_iface(
        hass,
        "52:54:00:20:01:24",
        "eth0",
        [
            ("10.10.20.24", 20, "static", "hass.lab.home.arpa"),
            ("10.10.40.24", 40, "static", "hass.iot.home.arpa"),
        ],
    )
    svc_hass = await add_service(
        ips_hass["10.10.20.24"],
        8123,
        "http",
        http_title="Home Assistant",
        url="http://10.10.20.24:8123",
    )

    workstation = await add_node(
        "workstation-dev",
        "client",
        180.0,
        610.0,
        custom_label="Dev Workstation",
        zone=z_study,
        vendor_oui="ASUSTek Computer",
        os_guess="Windows 11 Pro / WSL2",
    )
    ips_ws = await add_iface(
        workstation,
        "18:31:BF:77:88:01",
        "eth0",
        [("10.10.30.50", 30, "dhcp", "workstation.lan.home.arpa")],
        switch_port="gi8",
    )
    await add_service(ips_ws["10.10.30.50"], 22, "ssh")

    macbook = await add_node(
        "macbook-pro",
        "client",
        380.0,
        610.0,
        custom_label="MacBook Pro M3",
        zone=z_study,
        vendor_oui="Apple, Inc.",
        os_guess="macOS Sequoia",
    )
    await add_iface(
        macbook,
        "AC:DE:48:33:44:55",
        "en0",
        [("10.10.30.55", 30, "dhcp", "macbook.lan.home.arpa")],
        ap_bssid="78:8A:20:AA:01:10",
        ssid="Homelab-5G",
        rssi=-52,
    )

    # Randomized-MAC Ephemeral Wi-Fi Guest (F6:... -> LAA bit set)
    iphone = await add_node(
        "iphone-guest",
        "client",
        100.0,
        740.0,
        custom_label="Guest iPhone 15",
        vendor_oui="Randomized MAC",
        os_guess="iOS 18",
        trust_status="ephemeral",
    )
    await add_iface(
        iphone,
        "F6:5C:89:99:11:22",
        "wlan0",
        [("10.10.60.104", 60, "dhcp", "iphone-guest.guest.home.arpa")],
        ap_bssid="78:8A:20:AA:01:11",
        ssid="Homelab-Guest",
        rssi=-64,
    )

    # Rogue / Unknown device awaiting triage
    rogue_phone = await add_node(
        "unknown-pixel-7a",
        "client",
        100.0,
        850.0,
        custom_label="Unverified Wi-Fi Client",
        vendor_oui="Randomized MAC",
        os_guess="Android 15",
        trust_status="unknown",
        notes="New locally-administered MAC observed on Homelab-Guest.",
    )
    await add_iface(
        rogue_phone,
        "2A:4F:11:88:32:09",
        "wlan0",
        [("10.10.60.118", 60, "dhcp", None)],
        ap_bssid="78:8A:20:AA:01:11",
        ssid="Homelab-Guest",
        rssi=-68,
    )

    thermostat = await add_node(
        "esp32-thermostat",
        "iot",
        210.0,
        900.0,
        custom_label="Hallway Thermostat",
        zone=z_iot,
        vendor_oui="Espressif Inc.",
        os_guess="ESPHome RTOS",
        status="degraded",
        notes="Weak Wi-Fi RSSI (-79 dBm) reported on last poll.",
    )
    ips_esp = await add_iface(
        thermostat,
        "30:AE:A4:40:10:11",
        "wlan0",
        [("10.10.40.11", 40, "dhcp", "thermostat.iot.home.arpa")],
        ap_bssid="78:8A:20:AA:01:11",
        ssid="Homelab-IoT",
        rssi=-79,
    )
    await add_service(
        ips_esp["10.10.40.11"],
        80,
        "http",
        http_title="ESPHome Web UI",
        url="http://10.10.40.11",
    )

    cam = await add_node(
        "reolink-front-cam",
        "iot",
        410.0,
        900.0,
        custom_label="Front Door PoE Cam",
        zone=z_iot,
        vendor_oui="Reolink Innovation",
        os_guess="Embedded Linux",
        is_online=False,
        status="offline",
        notes="PoE port gi12 link down since maintenance window.",
    )
    ips_cam = await add_iface(
        cam,
        "EC:71:DB:40:10:99",
        "eth0",
        [("10.10.40.99", 40, "static", "frontcam.iot.home.arpa")],
        switch_port="gi12",
        is_online=False,
    )
    await add_service(
        ips_cam["10.10.40.99"],
        443,
        "https",
        http_title="Reolink Camera",
        url="https://10.10.40.99",
        is_online=False,
    )

    # 4. Links
    links_spec = [
        (opnsense, core_sw, "trunk", "igb0 -> gi1", "10GbE"),
        (core_sw, truenas, "trunk", "sfp+2", "10GbE"),
        (core_sw, pve01, "trunk", "sfp+1", "10GbE"),
        (core_sw, ap_study, "ethernet", "gi4 (PoE+)", "2.5GbE"),
        (core_sw, ap_living, "ethernet", "gi5 (PoE+)", "1GbE"),
        (core_sw, workstation, "ethernet", "gi8", "2.5GbE"),
        (core_sw, cam, "ethernet", "gi12 (PoE)", "100Mbps"),
        (ap_study, macbook, "wifi", "5GHz -52 dBm", "Wi-Fi 6"),
        (ap_living, iphone, "wifi", "5GHz -64 dBm", "Wi-Fi 6"),
        (ap_living, rogue_phone, "wifi", "5GHz -68 dBm", "Wi-Fi 6"),
        (ap_living, thermostat, "wifi", "2.4GHz -79 dBm", "Wi-Fi 4"),
        (pve01, traefik, "virtual_bridge", "vmbr0", "10GbE"),
        (pve01, docker_vm, "virtual_bridge", "vmbr0", "10GbE"),
        (pve01, pihole, "virtual_bridge", "vmbr0", "10GbE"),
        (pve01, grafana, "virtual_bridge", "vmbr0", "10GbE"),
        (pve01, hass, "virtual_bridge", "vmbr0 / vmbr40", "10GbE"),
    ]
    created_links: list[Link] = []
    for src, dst, ltype, plabel, slabel in links_spec:
        lnk = Link(
            source_node_id=src.id,
            target_node_id=dst.id,
            link_type=ltype,
            port_label=plabel,
            speed_label=slabel,
            is_online=src.is_online and dst.is_online,
            first_seen=now - timedelta(days=14),
            last_seen=now,
        )
        db.add(lnk)
        await db.flush()
        created_links.append(lnk)

    # 5. Rolling 24h Link Metrics for core & Wi-Fi links
    metric_patterns = {
        "trunk": [0.35, 0.38, 0.41, 0.36, 0.39, 0.44, 0.37, 0.40, 0.38, 0.36, 0.42, 0.37],
        "ethernet": [0.8, 0.9, 0.85, 1.1, 0.9, 0.82, 0.88, 0.95, 0.91, 0.84, 0.89, 0.86],
        "wifi": [4.2, 5.1, 8.4, 6.0, 14.5, 7.2, 5.8, 9.1, 6.4, 11.2, 7.0, 6.3],
        "virtual_bridge": [0.12, 0.14, 0.11, 0.15, 0.13, 0.12, 0.14, 0.13, 0.12, 0.11, 0.13, 0.12],
    }
    for lnk in created_links:
        if not lnk.is_online:
            continue
        series = metric_patterns.get(lnk.link_type, metric_patterns["ethernet"])
        is_degraded_wifi = lnk.target_node_id == thermostat.id
        for idx, base_rtt in enumerate(series):
            rtt = round(base_rtt * (2.6 if is_degraded_wifi else 1.0), 2)
            jitter = round(rtt * (0.35 if lnk.link_type == "wifi" else 0.08), 2)
            loss = 4.0 if (is_degraded_wifi and idx in (4, 9)) else 0.0
            db.add(
                LinkMetric(
                    link_id=lnk.id,
                    rtt_ms=rtt,
                    jitter_ms=jitter,
                    packet_loss_pct=loss,
                    sampled_at=now - timedelta(hours=(len(series) - idx) * 2),
                )
            )

    # 6. Reverse Proxy & Tunnel Routes
    db.add_all(
        [
            ProxyRoute(
                service_id=svc_gw_https.id,
                node_id=opnsense.id,
                domain="opnsense.home.arpa",
                target_url="https://10.10.10.1:443",
                provider="unbound",
                is_external=False,
                tls_enabled=True,
            ),
            ProxyRoute(
                service_id=svc_nas_https.id,
                node_id=truenas.id,
                domain="truenas.home.arpa",
                target_url="https://10.10.20.5:443",
                provider="traefik",
                is_external=False,
                tls_enabled=True,
            ),
            ProxyRoute(
                service_id=svc_pve.id,
                node_id=pve01.id,
                domain="proxmox.home.arpa",
                target_url="https://10.10.20.10:8006",
                provider="traefik",
                is_external=False,
                tls_enabled=True,
            ),
            ProxyRoute(
                service_id=svc_traefik.id,
                node_id=traefik.id,
                domain="traefik.home.arpa",
                target_url="https://10.10.20.20:443",
                provider="traefik",
                is_external=False,
                tls_enabled=True,
            ),
            ProxyRoute(
                service_id=svc_neto.id,
                node_id=docker_vm.id,
                domain="neto.home.arpa",
                target_url="http://10.10.20.21:8000",
                provider="nginx",
                is_external=False,
                tls_enabled=True,
            ),
            ProxyRoute(
                service_id=svc_grafana.id,
                node_id=grafana.id,
                domain="grafana.skynet5045.uk",
                target_url="http://10.10.20.23:3000",
                provider="cloudflare_tunnel",
                is_external=True,
                tls_enabled=True,
            ),
            ProxyRoute(
                service_id=svc_hass.id,
                node_id=hass.id,
                domain="hass.skynet5045.uk",
                target_url="http://10.10.20.24:8123",
                provider="cloudflare_tunnel",
                is_external=True,
                tls_enabled=True,
            ),
        ]
    )

    # 7. Docker Containers on docker-host-vm
    db.add_all(
        [
            Container(
                node_id=docker_vm.id,
                container_id="a81f4c92d101",
                name="neto-app",
                image="ghcr.io/gunnhil25/neto:latest",
                status="running",
                ports_json=["8000->8000/tcp"],
                compose_project="neto",
                last_seen=now,
            ),
            Container(
                node_id=docker_vm.id,
                container_id="b94e2a10f202",
                name="neto-db",
                image="postgres:16-alpine",
                status="running",
                ports_json=["5432/tcp"],
                compose_project="neto",
                last_seen=now,
            ),
            Container(
                node_id=docker_vm.id,
                container_id="c72d8b44e303",
                name="portainer",
                image="portainer/portainer-ce:2.21.4",
                status="running",
                ports_json=["9000->9000/tcp", "9443->9443/tcp"],
                compose_project="mgmt-stack",
                last_seen=now,
            ),
            Container(
                node_id=docker_vm.id,
                container_id="d15c0e71a404",
                name="uptime-kuma",
                image="louislam/uptime-kuma:1",
                status="running",
                ports_json=["3001->3001/tcp"],
                compose_project="monitoring",
                last_seen=now,
            ),
        ]
    )

    # 8. Inter-VLAN Firewall Matrix (5x5 policies)
    v10, v20, v30, v40, v60 = (
        vlan_by_tag[10].id,
        vlan_by_tag[20].id,
        vlan_by_tag[30].id,
        vlan_by_tag[40].id,
        vlan_by_tag[60].id,
    )
    fw_specs = [
        (v10, v20, "allow", "any", "any", "Mgmt full access to Servers", 10),
        (v10, v30, "allow", "any", "any", "Mgmt full access to LAN", 11),
        (v10, v40, "allow", "any", "any", "Mgmt full access to IoT", 12),
        (v30, v10, "allow", "tcp", "22,443", "Admin SSH/HTTPS from Trusted LAN", 20),
        (v30, v20, "allow", "any", "any", "Trusted LAN to Lab Services", 21),
        (v30, v40, "allow", "tcp", "80,443", "Trusted LAN to IoT UIs", 22),
        (v20, v40, "allow", "tcp", "80,1883", "Home Assistant to IoT", 30),
        (v20, v10, "block", "any", "any", "Isolate Servers from Mgmt", 31),
        (v40, v10, "block", "any", "any", "Block IoT -> Mgmt", 40),
        (v40, v20, "block", "any", "any", "Block IoT -> Servers (except Est/Rel)", 41),
        (v40, v30, "block", "any", "any", "Block IoT -> Trusted LAN", 42),
        (v60, v10, "block", "any", "any", "Block Guest -> Mgmt", 50),
        (v60, v20, "allow", "tcp", "80,443", "DMZ Ingress via Traefik", 51),
        (v60, v30, "block", "any", "any", "Block Guest -> Trusted LAN", 52),
        (v60, v40, "block", "any", "any", "Block Guest -> IoT", 53),
    ]
    for src_v, dst_v, act, proto, prange, desc, order in fw_specs:
        db.add(
            FirewallRule(
                source_vlan_id=src_v,
                dest_vlan_id=dst_v,
                action=act,
                protocol=proto,
                port_range=prange,
                description=desc,
                rule_order=order,
            )
        )

    # 9. Annotations
    db.add_all(
        [
            Annotation(
                text="WAN Uplink: Fiber 1Gbps symmetric (PPPoE)",
                canvas_x=540.0,
                canvas_y=30.0,
                font_size=13,
                color_hex="#38bdf8",
            ),
            Annotation(
                text="VLAN 10/20/30/40/60 tagged over 802.1Q SFP+ trunks",
                canvas_x=740.0,
                canvas_y=210.0,
                font_size=12,
                color_hex="#94a3b8",
            ),
            Annotation(
                text="Shift+Drag: Box Select • Dbl-Click: Quick Edit • Hover Link: 24h RTT",
                canvas_x=180.0,
                canvas_y=120.0,
                font_size=12,
                color_hex="#a78bfa",
            ),
        ]
    )

    # 10. Events (including drift & TLS expiry)
    db.add_all(
        [
            Event(
                event_type="tls_expiring",
                node_id=truenas.id,
                details_json={"ip": "10.10.20.5", "port": 443, "tls_cn": "truenas.lab.home.arpa", "days_left": 6},
                acknowledged=False,
                created_at=now - timedelta(minutes=10),
            ),
            Event(
                event_type="rogue_device",
                node_id=rogue_phone.id,
                details_json={"hostname": "unknown-pixel-7a", "mac": "2A:4F:11:88:32:09", "ssid": "Homelab-Guest"},
                acknowledged=False,
                created_at=now - timedelta(minutes=18),
            ),
            Event(
                event_type="node_offline",
                node_id=cam.id,
                details_json={"hostname": cam.hostname, "ip": "10.10.40.99", "port": "gi12"},
                acknowledged=False,
                created_at=now - timedelta(minutes=25),
            ),
            Event(
                event_type="port_opened",
                node_id=docker_vm.id,
                details_json={"ip": "10.10.20.21", "port": 8000, "service": "NETO Topology"},
                acknowledged=False,
                created_at=now - timedelta(hours=2),
            ),
            Event(
                event_type="ip_change",
                node_id=iphone.id,
                details_json={"old_ip": "10.10.60.101", "new_ip": "10.10.60.104"},
                acknowledged=False,
                created_at=now - timedelta(hours=5),
            ),
            Event(
                event_type="new_device",
                node_id=thermostat.id,
                details_json={"mac": "30:AE:A4:40:10:11", "ssid": "Homelab-IoT"},
                acknowledged=True,
                created_at=now - timedelta(days=1),
            ),
        ]
    )

    # 11. Baseline Snapshot for immediate Time-Travel Diff demo
    baseline_nodes = [
        {"id": opnsense.id, "hostname": "opnsense-gw", "status": "online", "services": ["10.10.10.1:443/tcp"]},
        {"id": core_sw.id, "hostname": "core-sw-24p", "status": "online", "services": ["10.10.10.2:22/tcp"]},
        {"id": truenas.id, "hostname": "truenas-01", "status": "online", "services": ["10.10.20.5:443/tcp", "10.10.20.5:445/tcp", "10.10.20.5:21/tcp"]},
        {"id": pve01.id, "hostname": "pve-01", "status": "online", "services": ["10.10.20.10:8006/tcp"]},
        {"id": docker_vm.id, "hostname": "docker-host-vm", "status": "online", "services": ["10.10.20.21:9000/tcp"]},
        {"id": cam.id, "hostname": "reolink-front-cam", "status": "online", "services": ["10.10.40.99:443/tcp"]},
    ]
    db.add(
        TopologySnapshot(
            label="Pre-Maintenance Baseline",
            snapshot_json={"nodes": baseline_nodes, "links": []},
            node_count=len(baseline_nodes),
            link_count=0,
            created_at=now - timedelta(days=2),
        )
    )

    await db.commit()
    return {
        "vlans": 5,
        "zones": 4,
        "nodes": 17,
        "links": len(links_spec),
        "annotations": 3,
        "events": 6,
        "proxy_routes": 7,
        "containers": 4,
        "firewall_rules": len(fw_specs),
    }
