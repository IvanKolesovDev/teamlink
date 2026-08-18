import asyncio
from sqlalchemy.future import select
from database import SessionLocal
from models import Game

async def main():
    # Полный список игр из твоего HTML-каталога
    games_data = [
        Game(slug="cs2", name="CS2"),
        Game(slug="dota2", name="Dota 2"),
        Game(slug="pubg", name="PUBG"),
        Game(slug="rust", name="Rust"),
        Game(slug="apex", name="Apex Legends"),
        Game(slug="r6", name="Rainbow Six Siege"),
        Game(slug="tf2", name="Team Fortress 2"),
        Game(slug="gtav", name="GTA V"),
        Game(slug="destiny2", name="Destiny 2"),
        Game(slug="warframe", name="Warframe"),
        Game(slug="l4d2", name="Left 4 Dead 2"),
        Game(slug="naraka", name="Naraka: Bladepoint")
    ]

    async with SessionLocal() as db:
        # Получаем список игр, которые уже есть в базе
        result = await db.execute(select(Game.slug))
        existing_slugs = result.scalars().all()

        # Отбираем только те, которых еще нет
        new_games = [g for g in games_data if g.slug not in existing_slugs]

        if new_games:
            db.add_all(new_games)
            await db.commit()
            print(f"Успех! Добавлено новых игр: {len(new_games)}")
        else:
            print("Все игры уже есть в базе!")

asyncio.run(main())