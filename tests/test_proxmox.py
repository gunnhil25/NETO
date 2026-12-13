import httpx
import pytest

from app.collectors.proxmox import ProxmoxCollector
from app.config import Settings


@pytest.mark.asyncio
async def test_proxmox_collector_maps_hypervisor_and_guests() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api2/json/cluster/resources":
            return httpx.Response(
                200,
                json={
                    "data": [
                        {"id": "node/pve-01", "type": "node", "node": "pve-01", "status": "online"},
                        {
                            "id": "qemu/200",
                            "type": "qemu",
                            "vmid": 200,
                            "name": "docker-host-vm",
                            "node": "pve-01",
                            "status": "running",
                        },
                        {
                            "id": "lxc/101",
                            "type": "lxc",
                            "vmid": 101,
                            "name": "reverse-proxy-lxc",
                            "node": "pve-01",
                            "status": "stopped",
                        },
                    ]
                },
            )
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport, base_url="https://pve.local:8006") as client:
        collector = ProxmoxCollector(Settings(proxmox_enabled=True), client=client)
        result = await collector.collect()

    assert result.source == "proxmox"
    assert len(result.nodes) == 3
    assert len(result.links) == 2

    hyp = next(n for n in result.nodes if n.hostname == "pve-01")
    assert hyp.node_type == "hypervisor"
    assert hyp.is_online is True

    vm = next(n for n in result.nodes if n.hostname == "docker-host-vm")
    assert vm.node_type == "vm"
    assert vm.parent_hostname == "pve-01"
    assert vm.is_online is True

    ct = next(n for n in result.nodes if n.hostname == "reverse-proxy-lxc")
    assert ct.node_type == "lxc"
    assert ct.is_online is False

    assert all(l.link_type == "virtual_bridge" and l.port_label == "vmbr0" for l in result.links)


@pytest.mark.asyncio
async def test_proxmox_collector_extracts_guest_macs_ips_and_os() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api2/json/cluster/resources":
            return httpx.Response(
                200,
                json={
                    "data": [
                        {"id": "node/pve", "type": "node", "node": "pve", "status": "online"},
                        {"id": "lxc/110", "type": "lxc", "vmid": 110, "name": "neto", "node": "pve", "status": "running"},
                        {"id": "qemu/200", "type": "qemu", "vmid": 200, "name": "win-vm", "node": "pve", "status": "running"},
                    ]
                },
            )
        if request.url.path == "/api2/json/nodes/pve/network":
            return httpx.Response(200, json={"data": [{"iface": "vmbr0", "address": "10.32.0.199"}]})
        if request.url.path == "/api2/json/nodes/pve/lxc/110/config":
            return httpx.Response(
                200,
                json={
                    "data": {
                        "ostype": "debian",
                        "net0": "name=eth0,bridge=vmbr0,hwaddr=BC:24:11:10:20:30,ip=10.32.0.110/24,tag=32,type=veth",
                    }
                },
            )
        if request.url.path == "/api2/json/nodes/pve/qemu/200/config":
            return httpx.Response(
                200,
                json={
                    "data": {
                        "ostype": "win11",
                        "net0": "virtio=52:54:00:AA:BB:CC,bridge=vmbr0",
                    }
                },
            )
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport, base_url="https://pve.local:8006") as client:
        collector = ProxmoxCollector(Settings(proxmox_enabled=True), client=client)
        result = await collector.collect()

    hyp = next(n for n in result.nodes if n.hostname == "pve")
    assert hyp.interfaces[0].ip_addresses[0].ip_address == "10.32.0.199"

    lxc = next(n for n in result.nodes if n.hostname == "neto")
    assert lxc.os_guess == "Debian Linux (LXC 110)"
    assert lxc.interfaces[0].mac_address == "BC:24:11:10:20:30"
    assert lxc.interfaces[0].ip_addresses[0].ip_address == "10.32.0.110"
    assert lxc.interfaces[0].ip_addresses[0].vlan_tag == 32

    vm = next(n for n in result.nodes if n.hostname == "win-vm")
    assert vm.os_guess == "Windows 11 (VM 200)"
    assert vm.interfaces[0].mac_address == "52:54:00:AA:BB:CC"
