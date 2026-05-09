import asyncio
import json
from app.services.sofascore import SofaScoreService

async def main():
    svc = SofaScoreService("https://api.sofascore.com")
    comments = await svc.get_match_comments(14083117)
    print(json.dumps(comments[2:4], indent=2))
    await svc.close()

asyncio.run(main())
