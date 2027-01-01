# 🧶 Grandma Purl's Ugly Check-in Butler

**Fly.io Hack-mas 2026 entry — Ugliest Sweater Award ($1,000), entered with a straight face and a blinking one.**

**Live demo: https://ugly-checkin-butler-cawz4.sprites.app** (Sprite kept running through judging, Jan 4–7)

![Grandma Purl demo](demo.png)

A personal agent that lives on a Fly.io Sprite and knits your daily check-ins
and expiry deadlines into a sweater so gloriously tacky that deadlines
surrender on sight. Every finished check-in knits another glowing row;
the tackiness meter only goes up. Grandma always knows your next stitch.

## What it does
- **Check-in & expiry board** — daily check-ins (with streaks), expiring freebies, hard deadlines; add your own, toggle done, state persists in a JSON file on the Sprite's disk across sleeps.
- **Agent briefing** — deterministic next-move logic (deadline > expiry > daily), longest-streak tracking, tackiness meter. No LLM, so it cannot hallucinate your deadlines.
- **The sweater** — procedural SVG, dashed borders, jingle bells, Comic Sans. Interface, design AND concept: a clean sweep.
- **GitHub connector proof (read)** — live `GET /user` + `GET /user/repos` through the Sprites connector gateway. No `Authorization` header is sent by the agent; the credential never enters the Sprite or this repo.
- **Issue wall (write closure)** — tick a finished row and Grandma `POST`s it onto this repo's [issue wall](https://github.com/ethenxuy/ugly-checkin-butler/issues) through the same gateway. One issue per task (spam-proof), failures stay retryable. Read proof is nice; write proof is a sweater with sleeves.
- **Real data, not demo filler** — the seeded rows are the author's actual life: a real **75-day Telegram check-in streak** (5 groups, daily), a real GOG free-game expiry (Jan 2 22:00 CST), a real free-server renewal window (Jan 4), and this very Hack-mas deadline (Jan 2 16:00 CST). Grandma is not role-playing; she is on shift.

## Stack
Python 3 standard library only (`app.py`, zero dependencies, one HTTP service
on port 8080) — runs happily on the free-plan credit.

Endpoints: `/` ugly UI · `/api/state` JSON briefing+tasks · `/connected`
connector proof JSON · `/health`.

## Deploy on a Sprite
```bash
# 1. Sign in (browser OAuth; never paste tokens anywhere)
fly auth login
# 2. Create the Sprite (free plan; stop immediately if a card is demanded)
fly sprites create --skip-console ugly-checkin-butler
# 3. Dashboard: organization -> Connectors -> Add connection -> GitHub (OAuth),
#    then grant access to this Sprite (name prefix: ugly-checkin-butler).
# 4. Copy app.py into the Sprite and register the HTTP service on 8080
#    (inside the Sprite: sprite-env services create ... --http-port 8080,
#     verify exact flags with sprite-env services --help).
#    The app auto-discovers the GitHub gateway via
#    `sprite-env connectors find github` (note: no `--json` flag — learned the hard way, see commit e60f580), or set
#    GITHUB_CONNECTOR_GATEWAY to the gateway base URL from the connector page.
# 5. Get the public URL
fly sprites url ugly-checkin-butler
```
Keep the Sprite running through judging (Jan 4–7); destroy it afterwards to stop any usage.

## Submission
- Code: this repo · Demo: https://ugly-checkin-butler-cawz4.sprites.app · Post on X tagging @flydotio.
- One-liner: "Grandma Purl lives on a Sprite, reads GitHub through a Sprites
  connector (key never on the box), and knits my daily check-ins and expiry
  deadlines into the ugliest sweater on the internet."

Built during Hack-mas 2026 (Dec 26, 2026 – Jan 1, 2027). No secrets in this repo.
