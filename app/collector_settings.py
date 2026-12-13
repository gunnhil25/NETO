from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings, get_settings
from app.models import CollectorConfig, Node

APP_SETUP_KEY = "__app_setup__"

SECRET_FIELDS: set[str] = {
    "opnsense_api_secret",
    "proxmox_token_secret",
    "snmp_community",
    "unifi_password",
    "webhook_url",
}

MASK_VALUE = "********"

COLLECTOR_FIELD_MAP: dict[str, dict[str, Any]] = {
    "subnet_scanner": {
        "enabled_field": "subnet_scan_enabled",
        "fields": ["subnet_scan_cidrs"],
    },
    "opnsense": {
        "enabled_field": "opnsense_enabled",
        "fields": [
            "opnsense_url",
            "opnsense_api_key",
            "opnsense_api_secret",
            "opnsense_verify_ssl",
        ],
    },
    "proxmox": {
        "enabled_field": "proxmox_enabled",
        "fields": [
            "proxmox_url",
            "proxmox_token_id",
            "proxmox_token_secret",
            "proxmox_verify_ssl",
        ],
    },
    "snmp_switch": {
        "enabled_field": "snmp_enabled",
        "fields": ["snmp_host", "snmp_port", "snmp_community", "snmp_version"],
    },
    "unifi": {
        "enabled_field": "unifi_enabled",
        "fields": [
            "unifi_url",
            "unifi_username",
            "unifi_password",
            "unifi_site",
            "unifi_verify_ssl",
        ],
    },
    "reverse_proxy": {
        "enabled_field": "proxy_enabled",
        "fields": [
            "traefik_api_url",
            "nginx_config_dir",
            "cloudflare_tunnel_config",
        ],
    },
    "docker_host": {
        "enabled_field": "docker_enabled",
        "fields": ["docker_hosts_json"],
    },
    "alerts": {
        "enabled_field": None,
        "fields": ["webhook_url"],
    },
}


def apply_collector_overrides(
    base: Settings, rows: list[CollectorConfig]
) -> Settings:
    updates: dict[str, Any] = {}
    for row in rows:
        spec = COLLECTOR_FIELD_MAP.get(row.collector_name)
        if not spec:
            continue
        enabled_field = spec.get("enabled_field")
        if enabled_field:
            updates[enabled_field] = bool(row.enabled)
        cfg = row.config_json or {}
        for f in spec["fields"]:
            if f in cfg and cfg[f] is not None:
                updates[f] = cfg[f]
        if row.collector_name == "alerts" and not row.enabled:
            updates["webhook_url"] = ""
    return base.model_copy(update=updates)


async def load_effective_settings(db: AsyncSession) -> Settings:
    base = get_settings()
    res = await db.execute(select(CollectorConfig))
    rows = list(res.scalars().all())
    return apply_collector_overrides(base, rows)


async def get_masked_collector_configs(db: AsyncSession) -> dict[str, dict[str, Any]]:
    base = get_settings()
    res = await db.execute(select(CollectorConfig))
    db_rows = {r.collector_name: r for r in res.scalars().all()}
    effective = apply_collector_overrides(base, list(db_rows.values()))

    out: dict[str, dict[str, Any]] = {}
    for name, spec in COLLECTOR_FIELD_MAP.items():
        row = db_rows.get(name)
        enabled_field = spec.get("enabled_field")
        if row is not None:
            enabled = bool(row.enabled)
            source = "db"
        elif enabled_field:
            enabled = bool(getattr(effective, enabled_field))
            source = "env"
        else:
            enabled = bool(getattr(effective, "webhook_url", ""))
            source = "env"

        cfg_out: dict[str, Any] = {}
        has_secrets: dict[str, bool] = {}
        for f in spec["fields"]:
            val = getattr(effective, f)
            if f in SECRET_FIELDS:
                has_val = bool(val)
                has_secrets[f] = has_val
                cfg_out[f] = MASK_VALUE if has_val else ""
            else:
                cfg_out[f] = val

        out[name] = {
            "enabled": enabled,
            "source": source,
            "config": cfg_out,
            "has_secrets": has_secrets,
        }
    return out


async def save_collector_config(
    db: AsyncSession,
    collector_name: str,
    enabled: bool,
    incoming_config: dict[str, Any],
) -> CollectorConfig:
    if collector_name not in COLLECTOR_FIELD_MAP:
        raise ValueError(f"Unknown collector: {collector_name}")

    spec = COLLECTOR_FIELD_MAP[collector_name]
    res = await db.execute(
        select(CollectorConfig).where(CollectorConfig.collector_name == collector_name)
    )
    row = res.scalar_one_or_none()
    existing_cfg = dict(row.config_json or {}) if row else {}

    base = get_settings()
    merged: dict[str, Any] = {}
    for f in spec["fields"]:
        if f in incoming_config:
            val = incoming_config[f]
            if f in SECRET_FIELDS and (val == MASK_VALUE or val == ""):
                # Preserve existing secret if user left password box masked/blank
                prev = existing_cfg.get(f) or getattr(base, f, "")
                merged[f] = prev
            else:
                merged[f] = val
        elif f in existing_cfg:
            merged[f] = existing_cfg[f]

    now = datetime.now(timezone.utc)
    if row is None:
        row = CollectorConfig(
            collector_name=collector_name,
            enabled=enabled,
            config_json=merged,
            updated_at=now,
        )
        db.add(row)
    else:
        row.enabled = enabled
        row.config_json = merged
        row.updated_at = now

    await db.commit()
    await db.refresh(row)
    return row


def build_draft_settings(
    effective: Settings,
    collector_name: str,
    enabled: Optional[bool],
    draft_config: Optional[dict[str, Any]],
) -> Settings:
    spec = COLLECTOR_FIELD_MAP.get(collector_name)
    if not spec:
        raise ValueError(f"Unknown collector: {collector_name}")

    updates: dict[str, Any] = {}
    enabled_field = spec.get("enabled_field")
    if enabled_field and enabled is not None:
        updates[enabled_field] = enabled
    elif enabled_field:
        updates[enabled_field] = True

    if draft_config:
        for f in spec["fields"]:
            if f in draft_config:
                val = draft_config[f]
                if f in SECRET_FIELDS and (val == MASK_VALUE or val == ""):
                    continue
                updates[f] = val
    return effective.model_copy(update=updates)


async def get_setup_status(db: AsyncSession) -> dict[str, Any]:
    setup_res = await db.execute(
        select(CollectorConfig).where(CollectorConfig.collector_name == APP_SETUP_KEY)
    )
    setup_row = setup_res.scalar_one_or_none()
    nodes_res = await db.execute(select(Node.id).limit(1))
    has_nodes = nodes_res.scalar_one_or_none() is not None

    configs = await get_masked_collector_configs(db)
    enabled_collectors = [
        name for name, entry in configs.items() if entry.get("enabled")
    ]
    completed = bool((setup_row and setup_row.enabled) or has_nodes or enabled_collectors)
    return {
        "setup_completed": completed,
        "has_nodes": has_nodes,
        "enabled_collectors": enabled_collectors,
    }


async def mark_setup_completed(db: AsyncSession) -> None:
    res = await db.execute(
        select(CollectorConfig).where(CollectorConfig.collector_name == APP_SETUP_KEY)
    )
    row = res.scalar_one_or_none()
    now = datetime.now(timezone.utc)
    if row is None:
        db.add(
            CollectorConfig(
                collector_name=APP_SETUP_KEY,
                enabled=True,
                config_json={"completed": True},
                updated_at=now,
            )
        )
    else:
        row.enabled = True
        row.config_json = {"completed": True}
        row.updated_at = now
    await db.commit()
