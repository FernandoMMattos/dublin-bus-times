# Dublin Bus Alarm

[![Tests](https://github.com/FernandoMMattos/dublin-bus-times/actions/workflows/tests.yml/badge.svg)](https://github.com/FernandoMMattos/dublin-bus-times/actions/workflows/tests.yml)

Sets my iPhone alarm for the latest bus or Luas that still gets me to work on time.

I work shifts, so the bus I need changes from day to day. I choose my shifts for the week in a small web app. Before each shift, my phone asks the server when to leave and sets an alarm for that minute, using timetables and live delays.

<p align="center">
  <img src="docs/screenshot.png" width="640" alt="The Week tab in light and dark mode: Morning, Evening or Off for each day, with the alarm time and bus under each working day">
</p>

## How it works

```mermaid
flowchart LR
    Planner["Week planner<br/>React + TypeScript"] -- shifts --> API
    Timetable["Timetables<br/>GTFS, every night"] --> API
    Live["Live delays<br/>GTFS-Realtime"] --> API
    API["FastAPI + SQLite<br/>on Fly.io"] -- "leave at 12:52" --> Shortcut["iOS Shortcut"]
    Shortcut --> Alarm["iPhone alarm"]
```

On a day with a 14:00 shift, `GET /plan` works out which shift it is from my week and returns:

```json
{
  "day": "2026-12-18",
  "slot": "evening",
  "message": "Evening shift at 14:00. Alarm at 12:52 for the 16 at 13:00 (Bus)",
  "leave_at": "12:52:00",
  "trip": {
    "journey": "Bus",
    "route": "16",
    "headsign": "Dublin Airport",
    "departs": "2026-12-18T13:00:15Z",
    "arrives": "2026-12-18T13:51:15Z"
  },
  "quiet": null
}
```

The Shortcut runs at 05:30 and 12:30 but only one run a day shows a notification: the other gets `"quiet": true` and sets the alarm silently.

The planner compares every journey in my profile, allows for the walk at both ends, and picks the one that lets me leave latest.

## Design decisions

- **A wrong alarm is worse than an early one.** If a bus is running early, the alarm moves earlier. If it's running late, the alarm stays put, because the bus may catch up. The later arrival still counts when checking I'd be on time.
- **It keeps working without live data.** If the live feed is down, the plan uses the timetable and says so in the message. If a nightly timetable update fails, the old timetable stays in place.
- **GTFS times aren't clock times.** A trip at `25:10` belongs to the day before, and times are counted from noon minus 12 hours, so they stay correct when the clocks change.
- **One small server.** FastAPI serves both the API and the built React app, so there's no CORS and only one thing to deploy. Only trips that use my stops are stored, which keeps the database small.
- **Private by default.** The web app signs in with passkeys, so there's no password to steal, and the session cookie can't be read by scripts. The Shortcut's key can only ask when to leave, not read or change anything. Only hashes of tokens are stored, a Content Security Policy limits the page to its own scripts, and my real stops never enter the repo.
- **It keeps watching after the alarm is set.** Every minute the server checks the plan again. If the bus is cancelled or I need to leave earlier, it sends a push notification through ntfy, and tapping it re-runs the Shortcut to move the alarm.
- **It says when it was down.** While it runs, the server saves the time every minute. When it starts, a gap of 5 minutes or more means it was down, so for the next day the web app shows a banner with the times and explains that Shortcuts couldn't set alarms then. Deploys restart it in seconds, so they don't count.
- **Fast and accessible, and kept that way.** Every page scores 100 in all four Lighthouse categories, on a simulated slow phone, and passes WCAG 2.2 AA in light and dark mode. Browser tests check both on every push, so a change that breaks either never deploys.

## Tech

| Part     | Built with                                                                     |
| -------- | ------------------------------------------------------------------------------ |
| Backend  | Python 3.14, FastAPI, Pydantic, SQLite, uv, pytest, Ruff, ty                   |
| Frontend | React 19, TypeScript, Vite, CSS Modules, Vitest, oxlint, Prettier              |
| Browser  | Playwright, axe, Lighthouse                                                    |
| Hosting  | Multi-stage Docker build on Fly.io, deployed by GitHub Actions when tests pass |
| Phone    | iOS Shortcuts automations                                                      |

```
.github/      tests on every push and pull request, then deploys main to Fly.io
backend/
  app/        API, sign-in, trip planner, GTFS reader, live feed, nightly refresh, uptime, admin commands
  profiles/   example.yaml, a profile to copy and import
  tests/
frontend/
  e2e/        browser tests, with a made-up timetable
  src/        api/, components/, hooks/, lib/
Dockerfile    builds the frontend, then the server image
fly.toml
```

## Run it locally

You need [uv](https://docs.astral.sh/uv/) and [Node.js](https://nodejs.org/).

**1. Get the timetables.** Download [Dublin Bus](https://www.transportforireland.ie/transitData/Data/GTFS_Dublin_Bus.zip) and [Luas](https://www.transportforireland.ie/transitData/Data/GTFS_LUAS.zip) into `backend/data/`, without unzipping them.

**2. Load the stops.** In `backend/`:

```sh
uv sync
uv run python -m app.cli load-gtfs data/GTFS_Dublin_Bus.zip data/GTFS_LUAS.zip
```

**3. Start the API.** Still in `backend/`, create a `.env` file with this line:

```sh
GTFS_DIR=data
```

Then start it:

```sh
uv run --env-file .env fastapi dev app/main.py
```

`GTFS_DIR` tells the server where the timetables are, so it can load the trips for the stops you pick. For live delays, get a free API key from the [NTA developer portal](https://developer.nationaltransport.ie/) and add `NTA_API_KEY=your-key` to the same file.

**4. Start the web app.** In `frontend/`:

```sh
npm install
npm run dev
```

Then, in `backend/`, run `uv run python -m app.cli invite me` and open the link it prints. Create a passkey with Windows Hello, Touch ID or your phone, and set up your shifts and journeys on the Trips tab. The Account tab makes the key your Shortcut uses and links the shared Shortcut, with the steps to set it up on an iPhone.

You can also write your profile as a file: copy `profiles/example.yaml`, look up stop IDs with `uv run python -m app.cli find-stop data/GTFS_Dublin_Bus.zip "o'connell"`, and save it with `uv run python -m app.cli import-profile me profiles/me.yaml`.

### Tests

```sh
uv run pytest         # in backend/
uv run ty check       # in backend/
npx vitest run        # in frontend/
npm run build         # in frontend/, then
npx playwright test   # browser tests, in your installed Chrome
```

The browser tests start the real server with an empty database and a made-up timetable. A virtual passkey signs up, signs in and plans a week. Then axe checks every page in light and dark mode, and Lighthouse must score 100 in all four categories.

GitHub Actions runs all of these on every push, along with the linters and a Docker build that must start and answer. When everything passes on `main`, it deploys to Fly.io.

## Inviting people

There's no sign-up page: people join by invite. Whoever runs the server invites people from the Account tab. To make that you, set your user ID as a Fly secret, in the repo root next to `fly.toml`:

```sh
fly secrets set OWNER_ID=me
```

An **Invite someone** card then shows on your Account tab. Type a user ID for them, like `anna` (lowercase letters, numbers and dashes), and copy the link. It works once, within 7 days, and whoever opens it first gets the account, so send each person their own link privately, never in a group chat. If it expires, or they need a passkey on a new phone, make another for the same ID: the card asks first, and their trips stay. On the Account tab they set their name, make their Shortcut key and turn on notifications, and they can delete their account there too.

If you can't sign in yourself, the command line still works:

```sh
fly ssh console -C "python -m app.cli invite anna"
```

## Backups

Everything the server keeps is one SQLite file on a Fly volume: accounts, trips, schedules and the loaded timetables. Fly snapshots the volume every day and keeps each snapshot for 5 days, so a restore loses at most a day of changes.

A restore was tested in December 2026. The newest snapshot was turned into a new volume and opened on a throwaway machine. It passed SQLite's integrity check, and every table was there.

To restore, in the repo root:

```sh
fly volumes list                                      # the ID of the volume called data
fly volumes snapshots list <volume id>                # oldest first: pick one marked created
fly volumes create data --snapshot-id <snapshot id> --region lhr --yes
fly machine list                                      # the ID of the running machine
fly machine clone <machine id> --attach-volume <new volume id>:/data
fly machine destroy <old machine id> --force
```

The clone is a copy of the running machine, with the same image, settings and secrets, but it starts on the restored volume. Keep the old volume until the app looks right, then delete it with `fly volumes destroy <old volume id>`.

## Limits

It's built for me and a few coworkers. These are the trade-offs I chose, and what I'd change for many more people:

- **One machine and one SQLite file.** It's simple and cheap, and the load is a few requests a minute. But if the machine or its volume fails, alarms stop until a restore, and up to a day of changes can be lost. For more people, I'd move to managed Postgres on two machines, or at least stream the database to storage with Litestream, so a restore loses seconds instead of a day.
- **Background work runs inside the web server.** The nightly timetable refresh, the alarm check every minute and the heartbeat are threads in the same process. On two machines they'd all run twice, so they'd move to a single worker, or take a lock in the database first.
- **iPhone only.** Shortcuts is the only way a server can set an iPhone alarm without an App Store app. Android would need its own app or an automation app like Tasker. A web app can send notifications, but it can't set an alarm.
- **Notifications use ntfy topics.** A topic name works like a password: anyone who knows it can read what's sent to it. With more people, I'd send them through Web Push or a native app, tied to each person's device.
- **The owner can see everyone's data.** Accounts, trips and schedules live in one file that whoever runs the server can open. That's fine among coworkers who know, and the Account tab says so, but a public service would need stricter access and a privacy policy.
- **Dublin only, for now.** The timetables are standard GTFS, so another city would mostly need its own feed links. The live delays use the NTA's API and key.

## Data

Timetables and live data come from the [National Transport Authority](https://www.transportforireland.ie/transitData/PT_Data.html), licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). This project isn't affiliated with the NTA, Dublin Bus or Luas.

The code is under the [MIT License](LICENSE).
