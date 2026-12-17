# ComeOff daily Instagram posts: playbook (v2, from 16 Dec 2026)

Two posts a day for ComeOff (the ride-planning app for Bangalore bikers, https://comeoff.in), scheduled in Buffer.
Look: dark and cinematic, real photos and real app screens, one accent colour (ComeOff yellow #ffb81c) used as a glow,
bold Inter Tight headlines in two tones (white line, grey line), JetBrains Mono for small labels. Gautam approved this
look on 16 Dec 2026 and asked to keep it exactly this way (`posts/2026-12-16.json`, `images/2026-12-16-*.png` are the reference for feature posts; `images/reference-ride-place.png` is the reference for everything about a place). Never go back to the v1
cartoon style (the old renderer has been removed): no script fonts, no drawn hills or clouds, no cartoon cards.

- **Gautam's rule, 17 Dec 2026: use the place-photo template for all automated posts.** The old glowing map streak confused people. Reference: `images/reference-ride-place.png`.
- **Post 1, 7:30 AM IST: ride spotlight** of the destination `pick.py brief` returns (it only returns rides that have a place photo).
  - Always `ride_place`: a photo of the actual place in the middle, the route as a plain strip with named stops, the ride card below. Never `ride_map`, and no glowing route lines.
  - If `render2.py` reports "route strip names collide", pass shorter `stops` (e.g. "Big Banyan Tree"), real places on the route only.
- **Post 2, 6:30 PM IST: feature, fact, tip or list.**
  - **Feature** (`showcase`) when `new_app_changes` holds a rider-facing change not posted yet. Use 2 screens from `screens/screens.json` that really show that feature. If no screen shows it, make a `fact`-style post about the feature instead; never pass off a screen of something else as the feature. Skip internal work (tests, admin, CI, security internals). Record only the commit you used.
  - Any post 2 about a place, or a tip/list where a place photo fits, sets `place` to a ride id from `place_photos`, so it gets the same look. The photo must show the place the post is about; for a general checklist or list any place photo is fine. Don't reuse post 1's photo the same day. If the place has no photo, choose another topic. Only feature posts use app screens instead.
  - Otherwise rotate by `recent_post2`: `fact` (from `fact_pool`), `checklist` (tips built from warnings across places), `list` (rides grouped by tags, e.g. sunrise rides, waterfall rides, forest roads). Showcase posts of existing features (planning, crew status, live map, SOS, rewards) are fine about once a week.

## Hard rules

1. Every fact comes from the brief (the app's data) or, for distance and time, from what an app screen in `screens/` shows. Never invent distances, times, fees, heights, history or dates. If it isn't in the data, leave it out. In `ride_map` HUDs, "big" is a short phrase (Sunrise run, Morning ride, Day out, Weekend ride), not a km figure.
2. No repeat of a post-2 topic or place within 21 days (`recent_post2`).
3. Writing: plain and human, short lines, no em dashes, no hype (pivotal, vibrant, nestled, hidden gem, breathtaking, must-visit, unforgettable, embark, journey, elevate, seamless), no "not just X but Y", at most 2 emoji per caption, straight quotes.
4. Photos: Gautam's own photos first (add `"own": true` in `photos/places.json`, no credit line). Otherwise only Wikimedia Commons files under CC BY, CC BY-SA, CC0 or public domain, with the credit line the renderer prints. Never blog, Google, Instagram or stock images. Check the file page: it must show that exact place (right name and coordinates; Ambaji Durga and the fort at Kaiwara are different hills), no recognisable people, and no request to contact the author before commercial use. Open the picture and look at it. App screens show the app's sample rider; never present their numbers as real user results.
5. Safety: never encourage speeding, night riding on forest roads, or bikes on the Bengaluru-Mysuru Expressway main carriageway.

## Templates (`render2.py`, see its docstring for fields)

- Headline `title`: "first line|second line", 2 to 4 words per line, max about 16 characters per line at the default size. `kicker`: CAPS, e.g. "RIDE GUIDE · SAVANDURGA". `sub`: one line, up to 46 characters.
- `ride_place`: `dest_id`, `route`, `kicker`, `title`, `sub` (up to 46 characters), `hud`; `stops` optional.
- `ride_photo` (only if Gautam asks): `labels` are 2 places on the near route in riding order (meetup, then a via town); `shield` a highway code from the route label (e.g. NH44) or ""; `pin` the destination in caps.
- HUD tiles: 3 of [LEAVE (research start time), ROUTE (route label, shortened), BEST/SEASON, GATES/OPEN, FUEL, BREAKFAST], each value up to 20 characters. `corner`: "FROM BANGALORE" unless a screen shows the MG Road figures.
- `showcase` tags: up to 3, positions tl/tr/bl/br, each line up to 22 characters. Strip: 2 to 4 steps, names up to 8 characters.
- `fact` text up to 230 characters; `checklist` up to 5 items of up to 42 characters; `list` up to 6 rows (right side: tags or start time, short).
- `render2.py` prints OVERFLOW when text doesn't fit: shorten and render again. Then open both PNGs with Read and check them by eye (labels not covering a bike or headline, nothing cut off).

## Captions

- Line 1: a hook under 70 characters. Then 3 to 6 short lines with the useful details from the data. Then: plan it with your crew on ComeOff, link in bio (comeoff.in).
- Last line: 8 to 12 hashtags, mixing #bangalorebikers #bangaloreriders #weekendride #motorcyclediaries #ridesafe #comeoff with place tags.
- Alt text: one plain sentence describing the image.

## Place photo library

`photos/places/<ride id>.jpg` with credit, licence and source in `photos/places.json`; checked picks still to download are in `photos/queue.json`.
Every day, after the posts are scheduled, add ONE photo (never more than 3 requests to Commons a run; it blocks bursts):
1. `python3 place_photo.py status --app app`. Take the first queued ride and run `python3 place_photo.py fetch <id>`.
2. If Commons is not reachable from the shell, and browser tools named mcp__remote-browser__* are available, open `https://commons.wikimedia.org/wiki/Special:FilePath/<file>?width=1600` there in a 1600x992 window, take one screenshot, crop the black borders, then `place_photo.py add`. If that fails too, stop for today.
3. If the queue is empty, look for one good file for a ride in `no_photo_yet`, check it against hard rule 4, and add it.
4. Look at the result, set `pos` so the subject is right of centre, commit. If fewer than 3 rides in `never_posted_with_photo` are left, say so in the daily message and ask Gautam for his own ride photos.
When every ride with a photo has been posted, `pick.py` repeats the oldest one: write a new headline and caption. That is fine; going back to the map streak is not.

## Daily steps

1. `git clone -b social https://github.com/gautamr2310/comeoff social && git clone --depth 30 https://github.com/gautamr2310/comeoff app`
2. `pip install playwright --break-system-packages -q` if missing; Chrome is at /usr/bin/google-chrome, else `python3 -m playwright install chromium`.
3. `python3 social/pick.py brief --app app > brief.json`, read it, write `posts.json` with two posts (files `YYYY-MM-DD-1-ride`, `YYYY-MM-DD-2-<kind>`).
4. `python3 social/render2.py posts.json out --app app`, fix any OVERFLOW, look at both images.
5. Buffer (Gautam's personal Buffer, org "My organization", id 6b2219b28dd8380436fdef05):
   - Copy the PNGs to `social/images/`, commit and push the social branch, note the commit sha. The workspace can't reach Buffer's upload server, so Buffer fetches each image from `https://raw.githubusercontent.com/gautamr2310/comeoff/<sha>/images/<file>.png` with `upload_asset` (url). Wait until each asset is `ready` (list_assets).
   - `list_channels`, pick the Instagram channel. For each post `create_post`: channelId, caption as text, assets `[{image:{id, metadata:{altText}}}]`, metadata `{instagram:{type:"post", shouldShareToFeed:true}}`, mode `customScheduled`, dueAt today 07:30:00+05:30 (post 1) and 18:30:00+05:30 (post 2); schedulingType `automatic`, or `notification` if the channel is a personal profile. If a time has passed, use the next free half hour.
   - First `list_posts` (status scheduled, that channel): skip a slot that already has today's ComeOff post.
   - No Instagram channel, or Buffer refuses: don't stop; send the posts instead and say in one line what Buffer said.
   - Send both PNGs (SendUserFile, status proactive) and one short message: what was scheduled and when, plus both captions and alt text.
6. `python3 social/pick.py record --date <today> --ride <id> --kind <kind> --topic "<short topic>" [--commit <sha used for a feature post>]`, then commit `history.json`, `posts/<date>.json` (copy of posts.json) and the images to the social branch and push. Never push to main.
