# dashboard/app.py
import os
import asyncio
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from dotenv import load_dotenv

from bot import bot

load_dotenv()

BASE_DIR = os.path.dirname(__file__)

app = FastAPI()

# Static & Templates
app.mount(
    "/static",
    StaticFiles(directory=os.path.join(BASE_DIR, "static")),
    name="static"
)

templates = Jinja2Templates(
    directory=os.path.join(BASE_DIR, "templates")
)

# ================= START BOT =================

@app.on_event("startup")
async def startup():
    token = os.getenv("DISCORD_TOKEN")

    if not bot.is_ready():
        asyncio.create_task(bot.start(token))

# ================= DASHBOARD =================

@app.get("/")
async def dashboard(request: Request):
    return templates.TemplateResponse(
        "index.html",
        {
            "request": request,
            "bot": bot
        }
    )

# ================= API =================

@app.get("/api/status")
async def status():
    return {
        "ready": bot.is_ready(),
        "user": str(bot.user) if bot.user else None,
        "guilds": len(bot.guilds)
    }

@app.post("/api/send-message")
async def send_message(data: dict):
    channel_id = int(data.get("channel_id"))
    message = data.get("message")

    channel = bot.get_channel(channel_id)

    if not channel:
        return JSONResponse(
            {"error": "Channel not found"},
            status_code=404
        )

    await channel.send(message)
    return {"success": True}

@app.post("/api/shutdown")
async def shutdown():
    await bot.close()
    return {"status": "Bot stopped"}
