# web/main.py
from fastapi import FastAPI, Request, Form
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
import uvicorn
import os
import asyncio

# هنا نفترض أن البوت موجود ككائن bot
from bot import bot  # تأكد أن bot.py و web/main.py في نفس المشروع

app = FastAPI(title="OBI Bot Web Control")

# تثبيت ملفات static (CSS/JS) إذا موجودة
app.mount("/static", StaticFiles(directory="static"), name="static")

# صفحة رئيسية بسيطة
@app.get("/", response_class=HTMLResponse)
async def index():
    return """
    <html>
    <head>
        <title>OBI Bot Control</title>
        <link rel="stylesheet" href="/static/style.css">
    </head>
    <body>
        <h1>OBI Bot Control Panel</h1>
        <form action="/play" method="post">
            <input type="text" name="query" placeholder="Song URL or search">
            <button type="submit">Play</button>
        </form>
        <form action="/stop" method="post">
            <button type="submit">Stop</button>
        </form>
    </body>
    </html>
    """

@app.post("/play")
async def play_song(query: str = Form(...)):
    # نفترض أن البوت عنده دالة _add_and_maybe_play
    for guild in bot.guilds:
        ctx = type("Ctx", (), {"guild_id": guild.id, "guild": guild, "user": guild.owner, "channel": guild.text_channels[0]})
        asyncio.create_task(bot.get_cog("MusicCog")._add_and_maybe_play(ctx, query))
    return {"status": "Playing", "query": query}

@app.post("/stop")
async def stop_music():
    for guild in bot.guilds:
        cog = bot.get_cog("MusicCog")
        cog.stop_flags[guild.id] = True
        vc = guild.voice_client
        if vc:
            vc.stop()
    return {"status": "Stopped"}

if __name__ == "__main__":
    uvicorn.run("web.main:app", host="0.0.0.0", port=8000, reload=True)
