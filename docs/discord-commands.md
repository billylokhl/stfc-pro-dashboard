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

## Adding it to a Discord server

Someone with the **Manage Server** permission does this once:

1. Open the link, with the app's ID and the server's ID filled in:
   `https://discord.com/oauth2/authorize?client_id=APPLICATION_ID&scope=applications.commands&guild_id=SERVER_ID&disable_guild_select=true`
2. Check that it names the right server, then choose **Authorize**.

It only adds the commands. No bot joins the member list, and it can't read messages or see who is in the server. To remove it, open **Server Settings > Integrations**.

Whoever owns the app gets two things ready first:

- **Let others add it.** In the Developer Portal, turn on **Bot > Public Bot**, or the link works only for the owner. It can be turned off again afterwards.
- **Let it answer there.** Add the server's ID to `SERVER_ID` in the Worker's settings, separated from any others by a comma. Anywhere else, the bot says it isn't set up for that server.

## Setting it up

The bot runs on Cloudflare Workers, which has a free plan, and only while someone is using a command. GitHub publishes it whenever `discord/` changes on `main`, once its tests pass.

1. **Create the app.** In the [Discord Developer Portal](https://discord.com/developers/applications), choose **New Application**. On **General Information**, note the **Application ID** and **Public Key**. On **Installation**, set the install link to **None**.
2. **Create the program.** In [Cloudflare](https://dash.cloudflare.com), create a Worker from the "Hello World" starter, named as in `discord/wrangler.toml`. In its settings, add these variables as plain text; none is secret:

   | Variable | Value |
   |---|---|
   | `DISCORD_PUBLIC_KEY` | The public key from step 1 |
   | `SERVER_ID` | The Discord servers it may answer in. Turn on **User Settings > Advanced > Developer Mode**, then right-click a server to copy its ID |

3. **Let GitHub publish it.** Put your own application ID in `.github/workflows/discord-publish.yml`, remove `OLD_SERVER_ID` there, and add these repository secrets. A part whose secret is missing is skipped.

   | Secret | Value |
   |---|---|
   | `CLOUDFLARE_API_TOKEN` | From **Account settings > Access management > Account API tokens** in Cloudflare, with the "Edit Cloudflare Workers" template |
   | `CLOUDFLARE_ACCOUNT_ID` | Shown beside your Workers |
   | `DISCORD_BOT_TOKEN` | From **Bot > Reset Token** in the Developer Portal. Only needed when the commands change; answering doesn't use it |

4. **Connect them.** Once the bot is published, put the Worker's address in **General Information > Interactions Endpoint URL** and save. Discord tests it straight away and refuses to save if something is wrong.
5. **Add it to a server,** as above.

Keep the tokens out of chats, files and the repository: whoever holds one controls the bot. To register the commands by hand instead, run `python discord/register.py`.

To try the bot on other data, set `ANSWERS_URL` in the Worker to the address of another `answers.json`, and remove it afterwards.

To run this for another dashboard, change `SITE` at the top of `discord/worker.js`.
