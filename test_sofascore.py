import asyncio
from curl_cffi.requests import AsyncSession

async def main():
    async with AsyncSession(impersonate='chrome') as s:
        r1 = await s.get('https://api.sofascore.com/api/v1/category/1/unique-tournaments')
        print('cat 1:', r1.status_code)
        r2 = await s.get('https://api.sofascore.com/api/v1/category/2/unique-tournaments')
        print('cat 2:', r2.status_code)

asyncio.run(main())
