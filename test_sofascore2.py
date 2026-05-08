import asyncio
from curl_cffi.requests import AsyncSession

async def main():
    async with AsyncSession(impersonate='chrome') as s:
        r1 = await s.get('https://api.sofascore.com/api/v1/sport/football/categories')
        data = r1.json()
        cat2 = [c for c in data.get('categories', []) if c['id'] == 2]
        print('cat2 football:', cat2)
        
        r2 = await s.get('https://api.sofascore.com/api/v1/sport/basketball/categories')
        data2 = r2.json()
        cat2_basketball = [c for c in data2.get('categories', []) if c['id'] == 2]
        print('cat2 basketball:', cat2_basketball)

asyncio.run(main())
