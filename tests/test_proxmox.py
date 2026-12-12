import httpx
import pytest

from app.collectors.proxmox import ProxmoxCollector
from app.config import Settings


@pytest.mark.asyncio
async def test_proxmox_collector_maps_hypervisor_and_guests() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/2/json/cluster/resources":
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
