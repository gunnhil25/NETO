from functools import lru_cache
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Database
    database_url: str = "sqlite+aiosqlite:///./neto.db"

    # App
    app_host: str = "0.0.0.0"
    app_port: int = 8000
    log_level: str = "INFO"

    # Scheduler
    discovery_enabled: bool = False
    discovery_interval_minutes: int = 5

    # OPNsense
    opnsense_enabled: bool = False
    opnsense_url: str = ""
    opnsense_api_key: str = ""
    opnsense_api_secret: str = ""
    opnsense_verify_ssl: bool = False

    # Proxmox VE
    proxmox_enabled: bool = False
    proxmox_url: str = ""
    proxmox_token_id: str = ""
    proxmox_token_secret: str = ""
    proxmox_verify_ssl: bool = False

    # SNMP Switch
    snmp_enabled: bool = False
    snmp_host: str = ""
    snmp_port: int = 161
    snmp_community: str = "public"
    snmp_version: str = "2c"

    # UniFi Controller
    unifi_enabled: bool = False
    unifi_url: str = ""
    unifi_username: str = ""
    unifi_password: str = ""
    unifi_site: str = "default"
    unifi_verify_ssl: bool = False

    # Async Service Prober
    prober_enabled: bool = True
    prober_ports: str = "22,53,80,443,445,3000,3389,5432,8000,8006,8080,8443,9000,9090"
    prober_timeout_seconds: float = 1.5
    prober_concurrency: int = 64

    # Drift Alerts & Extra Overlays
    webhook_url: str = ""
    proxy_enabled: bool = False
    nginx_config_dir: str = ""
    cloudflare_tunnel_config: str = ""
    traefik_api_url: str = ""
    docker_enabled: bool = False
    docker_hosts_json: str = "[]"
    latency_probe_enabled: bool = True

    # Built-in Subnet Scanner (optional fallback when no upstream controller is configured)
    subnet_scan_enabled: bool = False
    subnet_scan_cidrs: str = ""

    @property
    def prober_port_list(self) -> List[int]:
        ports: List[int] = []
        for raw in self.prober_ports.split(","):
            raw = raw.strip()
            if raw.isdigit():
                ports.append(int(raw))
        return ports

    @property
    def subnet_scan_cidr_list(self) -> List[str]:
        return [c.strip() for c in self.subnet_scan_cidrs.split(",") if c.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
