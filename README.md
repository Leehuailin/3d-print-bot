[中文](README.zh-CN.md)

# 3D Print Manager

One shared printer, a whole club waiting to use it. The queue used to live
in chat — someone shouts "I'm next", someone else forgets, and nobody
actually knows whose turn it is.

So I built a little Discord bot to run the queue. You type `/print`,
attach your model file, fill in material and quantity, and your job shows
up in the channel as a card everyone can see. When printing starts, one
click updates the card. When it's done, the bot pings you to come collect
your part and files the card away in a history channel.

That's the whole thing. One Python file, no database.

## What it does

- `/print` with a model file attached — that's how you join the queue
- A pop-up form asks for material and quantity, nothing else
- Your job becomes a public card: file, status, material, quantity, and
  who submitted it
- **Start Printing** flips the card to "Printing", right where it sits
- **Printing Complete** pings you, clears the card from the queue, and
  archives a copy in `#print-history`

## How it works

```
Discord ──► bot.py on Render (free tier) ──► Discord gateway
                │
                ├─ discord.py: command, form, queue cards
                └─ Flask: one-line keep-alive page
UptimeRobot ──ping every 5 min──► keep-alive page
```

There's no database behind this. The queue state lives in the card message
itself — the buttons edit the message, and that's the update. Simple, and
for a club-sized queue, enough.

The Flask page exists for one reason: Render's free tier puts idle
services to sleep after about 15 minutes, and a sleeping bot is an
offline bot. So the bot also serves a one-line web page, and UptimeRobot
pings it every 5 minutes. Render sees traffic, the instance stays awake,
the bot stays online.

I learned the margin lesson the hard way. My first setup pinged every
14 minutes with a 30-second timeout — just inside Render's 15-minute
sleep line, in theory. In practice, one late ping was all it took: the
instance slept, the next check hit a cold start that takes about a
minute, the 30-second timeout gave up first, and the monitor reported
503 for months. The bot wasn't broken; the knocking rhythm was. Five
minutes and a 60-second timeout fixed it, and it's been online since.

## Run your own

You'll need your own Discord application, your own token, and somewhere
to host it. About half an hour, start to finish.

### 1. Create the Discord app

1. In the [Discord Developer Portal](https://discord.com/developers/applications),
   create an application and add a bot.
2. Copy the bot token. It's a key — keep it out of your code and out of
   git.
3. Turn on one privileged intent: **Message Content**. That's the only
   one this bot asks for.
4. Invite the bot to your server with the `bot` and
   `applications.commands` scopes, and just three permissions:
   **View Channel**, **Send Messages**, **Embed Links**.
5. Make an archive channel (mine is `#print-history`). Turn on Developer
   Mode in Discord settings, right-click the channel, and copy its ID.

### 2. Set the environment variables

| Variable | What it is |
|---|---|
| `DISCORD_TOKEN` | Your bot token from the Developer Portal |
| `ARCHIVE_CHANNEL_ID` | The channel that receives completed cards |
| `PORT` | Render sets this for you; locally it defaults to `8080` |

The code only ever reads these names. The values live on your host,
never in the repo.

### 3. Try it locally first

```bash
pip install -r requirements.txt
DISCORD_TOKEN=... ARCHIVE_CHANNEL_ID=... python bot.py
```

When you see the bot come online, run `/print` in your server and walk a
test job through the whole flow: submit, start, complete, check the
archive.

### 4. Put it on Render

1. New **Web Service**, connect this repo, Python 3.
2. Build command: `pip install -r requirements.txt`
3. Start command: `python bot.py`
4. Add the environment variables from step 2.
5. Point an UptimeRobot HTTP(S) monitor at the service URL. Interval
   **5 minutes**, timeout **60 seconds** — not 14 and 30, trust me on
   this one.

## Known limitations

Honest list, because you'll hit these:

- **The file link expires.** The card links to your model file with a
  Discord signed URL, and those expire — often within about a day.
  Download the file when the card appears, not after the print finishes.
  The archived card has the same problem.
- **Restarts orphan old cards.** State lives in messages and memory, so
  after a restart, buttons on cards from before may stop responding, and
  the completion ping may not reach the right person. New cards work
  fine.
- **One archive channel per deployment.** It's a single environment
  variable. Run the bot in three servers and all three archive to the
  same place.
- **Anyone can press the buttons.** No permission gating yet. Fine for a
  club, not fine for a public server.
- **No cancel button, no time estimate.** You submit, you wait, you get
  pinged. Those are the obvious next steps if the queue ever gets busy.

## Tech stack

Python · discord.py 2.3.2 · Flask 3.0.0 · Render · UptimeRobot

## About

I built this in April 2026 because our shared printer queue was chaos.
It ran, then quietly died when the keep-alive settings turned out to be
too clever by one minute. In December 2026 I dug it back up, traced the
503s to the ping interval, fixed the margins, and verified the whole
flow end to end again — submit, print, ping, archive.

If your club has the same queue problem, steal the idea. The code's
right here.
