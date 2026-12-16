# ComeOff daily Instagram posts: playbook

Two posts a day for @comeoff (the ComeOff ride-planning app for Bangalore bikers, https://comeoff.in).

- **Post 1, morning (7:30 AM IST, scheduled in Buffer): ride spotlight.** The destination `pick.py brief` returns (least recently featured).
- **Post 2, evening (6:30 PM IST, scheduled in Buffer): app feature, ride fact, tip or list.**
  - A **feature** post when `new_app_changes` holds a rider-facing change not yet posted (new screen, new ride, rewards, sign-in fix that riders felt). Skip internal work: tests, admin portal, CI builds, security internals, refactors. One feature per post; if several are new, post the best one and leave the rest for later days (record only the commit you used).
  - Otherwise rotate by what `recent_post2` shows was used least lately: **fact** (from `fact_pool`), **tip** (a checklist built from warnings across places), **list** (e.g. sunrise rides, rides under 2 hours, waterfall rides, forest roads; built from `all_destinations` tags and `stay_hours`).

## Hard rules

1. Every fact comes from the brief (the app's researched data). Never invent distances, times, fees, heights, history or dates. If a number isn't in the brief, leave it out. Distances in km aren't in the data: don't print them.
2. Don't repeat a post-2 topic or place used in the last 21 days (`recent_post2`).
3. Writing: plain and human, short lines, no em dashes, no hype words (pivotal, vibrant, nestled, hidden gem, breathtaking, must-visit, unforgettable, embark, journey, elevate, seamless), no "not just X but Y", no emoji walls (at most 2 emoji per caption), no curly quotes.
4. Never name or tag real people, other brands' handles, or use other people's photos. The images are drawn by `render.py` only.
5. Safety: never encourage speeding, night riding on forest roads, or riding on the Bengaluru-Mysuru Expressway main carriageway. Gear up messaging is welcome.

## Image text limits (keep them or text overflows)

- title: 2 to 4 words, wrap 1 or 2 words in `*stars*` for yellow. sub: up to 55 characters.
- spotlight chips: 3 or 4, each up to 40 characters. list rows: up to 6, name up to 26 chars, right up to 12. steps: exactly 3, title up to 22, note up to 45. fact text: up to 230 characters. checklist items: up to 5, each up to 38 characters.
- `render.py` prints OVERFLOW if anything spills: shorten and render again. Then open both PNGs with the Read tool and look at them before sending.

## Captions

- Line 1: a hook under 70 characters. Then 3 to 6 short lines with the useful details (route idea, when to start, a warning from the data). Then a call to action: plan this ride with your crew on ComeOff, link in bio (comeoff.in).
- Hashtags on the last line: 8 to 12, mixing #bangalorebikers #bangaloreriders #weekendride #motorcyclediaries #ridesafe #comeoff with place tags (#nandihills etc).
- Alt text: one plain sentence describing the image.

## Daily steps

1. `git clone -b social https://github.com/gautamr2310/comeoff social && git clone --depth 30 https://github.com/gautamr2310/comeoff app`
2. `pip install playwright --break-system-packages -q` if missing; `python3 -m playwright install chromium` only if no Chrome at /usr/bin/google-chrome.
3. `python3 social/pick.py brief --app app > brief.json`, read it, write `posts.json` with two posts (files `YYYY-MM-DD-1-ride`, `YYYY-MM-DD-2-<kind>`). See `render.py` docstring for kinds and fields; spotlight scene by tags: sunrise/hills -> sunset, forest/wildlife -> forest, water/dam/falls/lake -> sky, else dark.
4. `python3 social/render.py posts.json out`, fix any OVERFLOW, look at both images.
5. Schedule both posts in Buffer (Gautam's personal Buffer, org "My organization", id 6b2219b28dd8380436fdef05):
   - Copy the PNGs to `social/images/`, commit and push the social branch, and note the commit sha. The workspace can't reach Buffer's upload server, so Buffer fetches each image from `https://raw.githubusercontent.com/gautamr2310/comeoff/<sha>/images/<file>.png` with `upload_asset` (url). Wait until each asset is `ready` (list_assets).
   - `list_channels` and pick the Instagram channel. Then for each post, `create_post`: channelId, the caption as text, assets `[{image:{id, metadata:{altText}}}]`, metadata `{instagram:{type:"post", shouldShareToFeed:true}}`, mode `customScheduled`, dueAt today 07:30:00+05:30 (post 1) and 18:30:00+05:30 (post 2). Use schedulingType `automatic`, or `notification` if the channel's type is a personal profile. If a time has already passed, use the next free half hour.
   - Before scheduling, `list_posts` with status scheduled for that channel: skip a slot that already has a ComeOff post for today (no duplicates if the task re-runs).
   - If there is no Instagram channel or Buffer refuses, don't stop: send the PNGs and captions instead (next step) and say in one line what Buffer said.
   - Send both PNGs (SendUserFile, status proactive) and one short message: what was scheduled in Buffer and when, plus both captions, so they can be checked or edited in Buffer before they go out.
6. `python3 social/pick.py record --date <today> --ride <id> --kind <kind> --topic "<short topic>" [--commit <sha used for a feature post>]`, then commit `history.json`, `posts/<date>.json` (copy of posts.json) and the images to the social branch and push.
