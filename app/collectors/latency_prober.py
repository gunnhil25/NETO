from __future__ import annotations

import asyncio
import statistics
import time
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.config import Settings, get_settings
from app.models import Interface, Link, LinkMetric, Node

CORE_NODE_TYPES = {"router", "switch", "ap", "hypervisor", "server"}


class LatencyProber:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    def is_enabled(self) -> bool:
        return bool(self.settings.latency_probe_enabled)

    async def measure_target(
        self, ip: str, port: int = 22, samples: int = 3, timeout: float = 1.0
    ) -> tuple[float, float, float]:
        rtts: list[float] = []
        losses = 0
        for _ in range(samples):
            t0 = time.perf_counter()
            try:
                _, writer = await asyncio.wait_for(
                    asyncio.open_connection(ip, port), timeout=timeout
                )
                elapsed_ms = (time.perf_counter() - t0) * 1000.0
                rtts.append(round(elapsed_ms, 2))
                writer.close()
                try:
                    await writer.wait_closed()
                except Exception:
                    pass
            except Exception:
                losses += 1
        avg_rtt = round(statistics.mean(rtts), 2) if rtts else 0.0
        jitter = round(statistics.pstdev(rtts), 2) if len(rtts) > 1 else 0.0
        loss_pct = round((losses / samples) * 100.0, 1)
        return avg_rtt, jitter, loss_pct

    async def probe_core_links(self, db: AsyncSession) -> int:
        if not self.is_enabled():
            return 0

        now = datetime.now(timezone.utc)
        cutoff = now - timedelta(hours=24)
        await db.execute(delete(LinkMetric).where(LinkMetric.sampled_at < cutoff))

        nodes_res = await db.execute(
            select(Node)
            .where(Node.node_type.in_(CORE_NODE_TYPES), Node.is_online.is_(True))
            .options(selectinload(Node.interfaces).selectinload(Interface.ip_addresses))
        )
        core_nodes = {n.id: n for n in nodes_res.scalars().all()}
        links_res = await db.execute(select(Link).where(Link.is_online.is_(True)))

        recorded = 0
        for link in links_res.scalars().all():
            target = core_nodes.get(link.target_node_id)
            if not target:
                continue
            target_ip = None
            for ifc in target.interfaces:
                if ifc.ip_addresses:
                    target_ip = str(ifc.ip_addresses[0].ip_address)
                    break
            if not target_ip:
                continue

            rtt, jitter, loss = await self.measure_target(target_ip)
            db.add(
                LinkMetric(
                    link_id=link.id,
                    rtt_ms=rtt,
                    jitter_ms=jitter,
                    packet_loss_pct=loss,
                    sampled_at=now,
                )
            )
            recorded += 1
        return recorded
