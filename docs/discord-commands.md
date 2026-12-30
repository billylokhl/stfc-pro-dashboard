# Discord commands

Members can ask the dashboard questions without leaving Discord:

| Command | Reply |
|---|---|
| `/progress` | What's new: who joined, left, leveled up or changed name, and who gained the most power, hostiles, player power destroyed and helps. Choose one stat for its top 10, one kind of news for the full list, or one player for everything that changed for them |
| `/player` | One of our members: ops, rank, power and recent changes. Also anyone in the other alliances the dashboard follows (alliance, ops and power), and people who left us (where they are now). Names are suggested as you type, ours first |
| `/activity` | How many members played every day, on some days or not at all, and who has been quiet. Choose one player to see their days one by one |

- **Little typing.** Sending `/activity` or `/progress` alone uses the usual length. Lengths are suggested (`/activity` takes any whole number too), and buttons under the reply switch to another length.
- **Every reply ends with a button** that opens the same thing on the dashboard.
- **Every reply is private** to the person who asked.
- **Everyone sees the same,** names included, as on the dashboard.
- **Answers are as fresh as the dashboard,** which is updated every few hours. Each reply says when its roster is from.
- **Nothing is read from stfc.pro.** After each check, `track.py answers` prepares `answers.json`, and the bot looks things up in it.
- **Gains are as stfc.pro reports them,** mistakes included, and match Progress on the dashboard. Only who gained most is listed, never who gained least.

## Where they work

In every channel where a member is allowed to use app commands. To limit that, open **Server Settings > Integrations** in Discord, choose the app, and pick the channels and roles that may use it, for the whole app or for one command.

## Setting it up

The bot runs on Cloudflare Workers, which has a free plan, and only while someone is using a command.

1. **Create the app.** In the [Discord Developer Portal](https://discord.com/developers/applications), choose **New Application**. On **General Information**, note the **Application ID** and **Public Key**.
2. **Keep it to yourself.** On **Installation**, set the install link to **None**; then on **Bot**, turn off **Public Bot**.
3. **Create the program.** In [Cloudflare](https://dash.cloudflare.com), create a Worker, replace its code with `discord/worker.js`, and deploy it.
4. **Give it its settings.** In the Worker's settings, add these variables and deploy again. None is secret.

   | Variable | Value |
   |---|---|
   | `DISCORD_PUBLIC_KEY` | The public key from step 1 |
   | `SERVER_ID` | Your Discord server's ID. Turn on **User Settings > Advanced > Developer Mode**, then right-click the server to copy it |

5. **Connect them.** Back on **General Information**, put the Worker's address in **Interactions Endpoint URL** and save. Discord tests it straight away and refuses to save if something is wrong.
6. **Add it to your server.** Open `https://discord.com/oauth2/authorize?client_id=APPLICATION_ID&scope=bot+applications.commands`, with your own application ID. It needs no permissions.
7. **Register the commands.** On **Bot**, choose **Reset Token** and copy it. Run `python discord/register.py` and paste the token when asked. It isn't stored. The bot never needs it again, so you can reset it afterwards.

Keep the token out of chats, files and the repository: whoever holds it controls the bot.

To try the bot on other data, set `ANSWERS_URL` in the Worker to the address of another `answers.json`, and remove it afterwards.

To run this for another dashboard, change `SITE` at the top of `discord/worker.js`.
