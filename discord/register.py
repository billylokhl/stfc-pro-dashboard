"""Tell Discord which commands the bot has. Run once, and again whenever commands.json changes.

  python discord/register.py

Asks for the bot's token without showing it, uses it once, and saves it nowhere. Where nobody can answer,
set APPLICATION_ID, SERVER_ID and DISCORD_BOT_TOKEN instead.
"""
import getpass
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path


def main():
    app, server = ((os.environ.get(name) or input(f"{what} ID: ")).strip() for name, what in (("APPLICATION_ID", "Application"), ("SERVER_ID", "Discord server")))
    if not (app.isdigit() and server.isdigit()):
        sys.exit("Both IDs are plain numbers.")
    token = (os.environ.get("DISCORD_BOT_TOKEN") or getpass.getpass("Bot token (stays hidden as you paste it): ")).strip()
    request = urllib.request.Request(
        f"https://discord.com/api/v10/applications/{app}/guilds/{server}/commands", method="PUT",
        data=json.dumps(json.loads((Path(__file__).parent / "commands.json").read_text())).encode(),
        headers={"Authorization": f"Bot {token}", "Content-Type": "application/json", "User-Agent": "DiscordBot (https://github.com/billylokhl/stfc-pro-dashboard, 1.0)"})
    try:
        with urllib.request.urlopen(request, timeout=30) as r:
            print("Ready:", ", ".join("/" + c["name"] for c in json.load(r)))
    except urllib.error.HTTPError as e:
        sys.exit({401: "Discord didn't accept that token.", 403: "The app isn't in that server yet. Add it first."}.get(e.code, f"Discord answered HTTP {e.code}: {e.read(500).decode(errors='replace')}"))
    except (OSError, ValueError) as e:
        sys.exit(f"That didn't work ({type(e).__name__}).")


if __name__ == "__main__":
    main()
