
import os
import json
import asyncio
import aiohttp
import discord
from discord import app_commands
from discord.ext import tasks
from dotenv import load_dotenv

load_dotenv()

DISCORD_BOT_TOKEN = os.getenv("DISCORD_BOT_TOKEN")
HYPIXEL_API_KEY = os.getenv("HYPIXEL_API_KEY")
WATCH_CHANNEL_ID = int(os.getenv("WATCH_CHANNEL_ID", "0"))

WATCHLIST_FILE = "watchlist.json"
CHECK_INTERVAL_SECONDS = 300  # 5 minutes

MINECRAFT_PROFILE_API = "https://api.mojang.com/users/profiles/minecraft/{username}"
HYPIXEL_STATUS_API = "https://api.hypixel.net/v2/status?uuid={uuid}"

intents = discord.Intents.default()
client = discord.Client(intents=intents)
tree = app_commands.CommandTree(client)

session = None

def load_watchlist():
    if not os.path.exists(WATCHLIST_FILE):
        return {"players": {}}
    with open(WATCHLIST_FILE, "r") as f:
        return json.load(f)

def save_watchlist(data):
    with open(WATCHLIST_FILE, "w") as f:
        json.dump(data, f, indent=2)

async def get_uuid(username):
    global session
    async with session.get(MINECRAFT_PROFILE_API.format(username=username)) as resp:
        if resp.status != 200:
            return None
        data = await resp.json()
        return data.get("id")

async def get_status(uuid):
    global session
    headers = {"API-Key": HYPIXEL_API_KEY}
    async with session.get(HYPIXEL_STATUS_API.format(uuid=uuid), headers=headers) as resp:
        data = await resp.json()
        session_data = data.get("session", {})
        return session_data.get("online", False), session_data

@client.event
async def on_ready():
    global session
    session = aiohttp.ClientSession()
    await tree.sync()
    check_players.start()
    print(f"Logged in as {client.user}")

@tree.command(name="watch", description="Watch a Hypixel player")
async def watch(interaction: discord.Interaction, username: str):
    await interaction.response.defer(ephemeral=True)

    uuid = await get_uuid(username)
    if not uuid:
        await interaction.followup.send("Username not found.", ephemeral=True)
        return

    data = load_watchlist()
    players = data["players"]

    if uuid in players:
        await interaction.followup.send("Already watching that player.", ephemeral=True)
        return

    players[uuid] = {"username": username, "online": False}
    save_watchlist(data)

    await interaction.followup.send(f"Now watching {username}", ephemeral=True)

@tree.command(name="unwatch", description="Stop watching a player")
async def unwatch(interaction: discord.Interaction, username: str):
    await interaction.response.defer(ephemeral=True)

    uuid = await get_uuid(username)
    data = load_watchlist()
    players = data["players"]

    if uuid not in players:
        await interaction.followup.send("Player not in watchlist.", ephemeral=True)
        return

    del players[uuid]
    save_watchlist(data)

    await interaction.followup.send(f"Stopped watching {username}", ephemeral=True)

@tree.command(name="watchlist", description="Show tracked players")
async def watchlist(interaction: discord.Interaction):
    data = load_watchlist()
    players = data["players"]

    if not players:
        await interaction.response.send_message("Watchlist empty.", ephemeral=True)
        return

    lines = []
    for p in players.values():
        status = "🟢 Online" if p["online"] else "🔴 Offline"
        lines.append(f"{p['username']} — {status}")

    msg = "\n".join(lines)

    await interaction.response.send_message(msg, ephemeral=True)

@tasks.loop(seconds=CHECK_INTERVAL_SECONDS)
async def check_players():
    channel = client.get_channel(WATCH_CHANNEL_ID)
    data = load_watchlist()
    players = data["players"]

    for uuid, info in players.items():
        username = info["username"]

        try:
            online, session_data = await get_status(uuid)
        except:
            continue

        if online and not info["online"]:
            await channel.send(f"🟢 {username} logged onto Hypixel")

        info["online"] = online
        await asyncio.sleep(2)

    save_watchlist(data)

client.run(DISCORD_BOT_TOKEN)
