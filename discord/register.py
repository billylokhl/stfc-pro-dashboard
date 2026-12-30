"""Tell Discord which commands the bot has. Run once, and again whenever commands.json changes.

  python discord/register.py

They appear in every server the app is in, and in any it is added to later. The bot answers only in the servers named
in its own SERVER_ID setting. Asks for the bot's token without showing it, uses it, and saves it nowhere. Where nobody
can answer, set APPLICATION_ID and DISCORD_BOT_TOKEN instead.

Commands can also belong to one server, which is how ours began. Set OLD_SERVER_ID to remove those, or that server
lists everything twice.
"""
import getpass
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

ONLY_IN_SERVERS = {"contexts": [0], "integration_types": [0]}  # not in private messages, and not added by one person for themselves


def replace(app, token, where, commands):
    """Make these the only commands there. Returns their names."""
    request = urllib.request.Request(
        f"https://discord.com/api/v10/applications/{app}/{where}commands", method="PUT", data=json.dumps(commands).encode(),
        headers={"Authorization": f"Bot {token}", "Content-Type": "application/json", "User-Agent": "DiscordBot (https://github.com/billylokhl/stfc-pro-dashboard, 1.0)"})
    try:
        with urllib.request.urlopen(request, timeout=30) as r:
            return ["/" + c["name"] for c in json.load(r)]
    except urllib.error.HTTPError as e:
        sys.exit("Discord didn't accept that token." if e.code == 401 else f"Discord answered HTTP {e.code}: {e.read(500).decode(errors='replace')}")
    except (OSError, ValueError) as e:
        sys.exit(f"That didn't work ({type(e).__name__}).")


def main():
    app, old = (os.environ.get("APPLICATION_ID") or input("Application ID: ")).strip(), os.environ.get("OLD_SERVER_ID", "").strip()
    if not app.isdigit() or old and not old.isdigit():
        sys.exit("IDs are plain numbers.")
    token = (os.environ.get("DISCORD_BOT_TOKEN") or getpass.getpass("Bot token (stays hidden as you paste it): ")).strip()
    commands = json.loads((Path(__file__).parent / "commands.json").read_text())
    print("Ready:", ", ".join(replace(app, token, "", [c | ONLY_IN_SERVERS for c in commands])))
    if old:
        replace(app, token, f"guilds/{old}/", [])
        print("Removed the copies that belonged to one server.")


if __name__ == "__main__":
    main()
