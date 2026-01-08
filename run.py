from hypercorn.asyncio import serve
from hypercorn.config import Config
import asyncio

from app.sentinel import app  # sentinel.py will need to be updated to use Quart

if __name__ == "__main__":
    config = Config()
    config.bind = ["0.0.0.0:5000"]
    asyncio.run(serve(app, config))
