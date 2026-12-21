[中文](README.zh-CN.md)

# 3D Print Manager

A Discord bot that manages the print queue for a shared 3D printer. Jobs are
submitted with a slash command, tracked as status cards in a public channel,
and archived on completion. The entire service is a single Python file
(`bot.py`), deployed on Render's free tier with an external keep-alive ping.

## Overview

Shared printers in clubs and labs usually coordinate through chat messages,
which makes queue order hard to track. This bot replaces that with a visible,
structured queue inside Discord:

1. A user submits a job with `/print` and attaches the model file.
2. A modal form collects the material and quantity.
3. The job is posted to the channel as a queue card showing the file, status,
   material, quantity, and submitter.
4. The operator clicks **Start Printing** when the job begins; the card
   updates in place.
5. On completion, **Printing Complete** pings the submitter, removes the card
   from the queue channel, and posts a copy to an archive channel
   (`#print-history`).

There is no database. Queue state is stored in the card message itself and
updated through button interactions.

## Demo

A one-minute walkthrough of the submission and queue workflow:
[watch on YouTube](https://www.youtube.com/watch?v=-Yk1Fmhjr-Q)
([中文版](https://www.youtube.com/watch?v=J9FvcuaOsLs)).
Simulated UI walkthrough with narration, not a screen recording.

## Features

- `/print` slash command with a required model-file attachment
- Modal form for material and quantity
- Public queue card per job (file, status, material, quantity, submitter)
- **Start Printing** button: updates the card status in place
- **Printing Complete** button: pings the submitter, deletes the queue card,
  and forwards a completed card to the archive channel
- Built-in Flask keep-alive endpoint for free-tier hosting (see Architecture)

## Architecture

| Component | Role |
|---|---|
| Discord bot (`discord.py`) | Slash command, modal form, queue-card view and button handlers; connects to the Discord gateway |
| Flask keep-alive page | Serves `GET /` from a background thread in the same process, so the hosting platform sees a live web service |
| Render (free Web Service) | Hosts the process; auto-deploys from this repository; holds the environment variables |
| UptimeRobot | Sends an HTTP request to the keep-alive page every 5 minutes to prevent free-tier spin-down |

```
Discord server ──► bot.py on Render ──► Discord gateway
                      ├─ discord.py: /print, modal, queue cards
                      └─ Flask: keep-alive page on GET /
UptimeRobot ──HTTP ping every 5 min──► keep-alive page
GitHub repository ──auto-deploy──► Render
```

Secrets are never stored in the repository. The bot token and archive
channel ID are read from environment variables at runtime (see Deployment).

## Deployment

### 1. Create the Discord application

1. In the [Discord Developer Portal](https://discord.com/developers/applications),
   create an application and add a bot. Copy the bot token.
2. Enable the **Message Content** privileged gateway intent. No other
   privileged intents are required.
3. Invite the bot to the target server with the `bot` and
   `applications.commands` scopes and the following permissions:
   View Channel, Send Messages, Embed Links.
4. Create an archive channel (e.g. `#print-history`). With Developer Mode
   enabled in Discord settings, copy the channel ID.

### 2. Environment variables

| Variable | Description |
|---|---|
| `DISCORD_TOKEN` | Bot token from the Developer Portal. Never commit this value. |
| `ARCHIVE_CHANNEL_ID` | ID of the channel that receives completed-job cards. |
| `PORT` | Port for the keep-alive page. Set automatically by Render; defaults to `8080` locally. |

### 3. Run locally

```bash
pip install -r requirements.txt
DISCORD_TOKEN=... ARCHIVE_CHANNEL_ID=... python bot.py
```

### 4. Deploy on Render

1. Create a new **Web Service** from this repository (Python 3 runtime, free
   instance type).
2. Build command: `pip install -r requirements.txt`
3. Start command: `python bot.py`
4. Add the environment variables listed above.
5. Verify the service URL returns `3D Print Bot is running smoothly!` and
   the bot shows as online in Discord.

### 5. Keep-alive monitor

Render's free tier spins the instance down after roughly 15 minutes without
web traffic, which takes the bot offline. Configure an UptimeRobot HTTP(S)
monitor against the service URL with:

- **Interval: 5 minutes**
- **Timeout: 60 seconds**

Operational note: an earlier configuration used a 14-minute interval with a
30-second timeout. The 1-minute margin against the 15-minute idle threshold
left no room for scheduling jitter; once the instance spun down, the
~50-second cold start exceeded the 30-second check timeout, and the monitor
reported continuous 503 errors for several months even though the service
itself was functional. The 5-minute / 60-second configuration provides
adequate margin on both parameters and has kept the bot online since.

## Known limitations

- **State is stored in messages, not a database.** If the service restarts,
  buttons on existing cards may stop responding, and the submitter recorded
  in memory for the completion ping can be lost. New submissions work
  normally after a restart.
- **Model-file links expire.** The card links to the Discord attachment URL,
  which is a signed link with a limited lifetime. Download the file when the
  job is submitted rather than relying on the card (including archived
  cards) later.
- **Single archive channel.** One `ARCHIVE_CHANNEL_ID` is configured per
  deployment; if the bot serves multiple servers, completed cards from all
  of them go to the same archive channel.
- **No permission gating or cancellation.** Any member who can see the queue
  channel can press the buttons, and there is no cancel action or print-time
  estimate. These are possible extensions, not current features.
- **Free-tier cold starts.** If the keep-alive ping lapses, the instance
  sleeps and the bot is offline until the next request wakes it
  (approximately one minute).

## Tech stack

Python · discord.py 2.3.2 · Flask 3.0.0 · Render · UptimeRobot

## About

Developed in April 2026 to manage the queue for a shared printer in a
student club. In December 2026 the deployment was re-verified end to end
(submission, status updates, completion ping, and archiving), the keep-alive
configuration was corrected as described above, and the codebase and
documentation were prepared for public release.
