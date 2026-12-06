import asyncio
import sys

import httpx


async def main():
    scan_id = sys.argv[1]
    async with httpx.AsyncClient(base_url="http://127.0.0.1:8000", trust_env=False) as c:
        r = await c.get(f"/api/v1/scans/{scan_id}/violations")
        for v in r.json()[:30]:
            print(
                f"{v['violation_type']:22} {v['word']:22} "
                f"conf={v['confidence']} nf={v['normal_form']}"
            )


asyncio.run(main())
