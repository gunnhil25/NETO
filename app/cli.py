from __future__ import annotations

import argparse
import asyncio
import json

from app.database import AsyncSessionLocal, init_db
from app.seed import seed_demo_data


async def _run_seed(reset: bool) -> dict[str, int]:
    await init_db()
    async with AsyncSessionLocal() as db:
        return await seed_demo_data(db, reset=reset)


def main() -> None:
    parser = argparse.ArgumentParser(description="NETO management CLI")
    parser.add_argument(
        "--seed-demo",
        action="store_true",
        help="Populate realistic 5-VLAN homelab topology demo data",
    )
    parser.add_argument(
        "--no-reset",
        action="store_true",
        help="Skip clearing existing rows before seeding",
    )
    args = parser.parse_args()

    if args.seed_demo:
        result = asyncio.run(_run_seed(reset=not args.no_reset))
        print(json.dumps({"status": "seeded", "counts": result}, indent=2))
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
