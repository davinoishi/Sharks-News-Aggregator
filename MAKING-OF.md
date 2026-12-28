# Making of Sharks News

The running story of this project: what got decided, what got tested, and what turned out
to be wrong. Appended to after every working session. Newest entry at the bottom. Rules:
`CLAUDE.md` in the Projects-AI root.

The point of this file is the wrong turns. README.md says where things landed; this is
the record of how, so a decision doesn't get re-litigated in six months because nobody
remembers why it went the way it did.

---

## Session 1 — 8 Oct 2026: the file starts

Created in the Projects-AI making-of review, which found this project had no making-of.
Nothing in the project itself changed in that session.

**Before this file:** 206 commits from 21 Jan 2026 in git log, and `docs/IMPROVEMENT_PLAN.md` with its archive, which hold the numbered briefs and the superseded plans (RM-1, the RSSHub route, gave way to brief 17 on 4 Sep 2026).

## Session 2 — 8 Oct 2026: Google Search Console verification file

Davin got the HTML-file verification method from Search Console for
`https://wplepla23gjn.nobgp.link/` and dropped `google68323acf17ad7172.html` in the
Projects-AI root. It went into `web/public/`, which Next.js serves at the site root.

**Checked before adding, not assumed:** `web/middleware.ts` matches only `/admin/:path*`
and `/api/admin/:path*`, so the file isn't behind Basic auth. `next.config.js` puts
`Cache-Control: no-cache, no-store, must-revalidate` on it (it isn't in the exclusion
list), which is harmless for a file Google fetches once per check. The web Dockerfile does
`COPY . .` before `npm run build`, so the file only reaches production through an image
rebuild, not a restart.

**Committed to GitHub** on purpose: the file is public at a URL anyway and carries no
secret, and keeping it in the repo means a rebuild from `main` can't drop it and silently
unverify the property.

**Deploy — WRONG PLAN:** pi5-ai2 tracks `main` at `/opt/Sharks-News-Aggregator` (it was at
`240236e`, clean), so the plan was PR → merge → `git pull` on the Pi → rebuild `web`. The
push never left the Mac: from the Claude session's sandbox, `git push` failed with
`fatal: could not read Username for 'https://github.com': Device not configured` and
`gh pr create` with `x509: OSStatus -26276` (no keychain access in the sandbox).

**What shipped instead:** the file was written straight to
`/opt/Sharks-News-Aggregator/web/public/` over the noBGP MCP (`fs_write`, sha256
`17fd42d9…49e49f`, matching the local copy), then
`docker compose -f docker-compose.yml -f docker-compose.pi.yml up -d --build web` (exit 0,
about 3 min on the Pi; compose also recreated `api` as a dependency of `web`). Verified:
`curl https://wplepla23gjn.nobgp.link/google68323acf17ad7172.html` → `200 text/html`, body
`google-site-verification: google68323acf17ad7172.html`; homepage still 200.

**Left open:** the commit (`claude/google-search-console-verify` branch) still has to be
pushed and merged from a machine with GitHub credentials. Until then the file is an
untracked file on the Pi, and the next `git pull` that brings it in will refuse to
overwrite it: delete the Pi copy first (`rm web/public/google68323acf17ad7172.html`), then
pull. Not verified that the Search Console "Verify" button has been pressed.

**Closed, same day:** Davin pushed the branch and merged it as #167 (`0e7d4a7`); the merge
couldn't be done from the Claude session either (`gh` TLS failure again, `gh auth token`
empty in the sandbox). On the Pi: `rm` of the untracked copy, `git pull --ff-only`
(`34d8411`… → `0e7d4a7`, clean, no longer behind), and the tracked file hashed to the same
`17fd42d9…49e49f` as the hand-placed one. Rebuilt `web` (exit 0, 17 s, cache hit, `api`
recreated again as a dependency). Public checks after: the verification file, `/`, `/rss`
and `/sitemap.xml` all 200. Still not verified that Search Console's "Verify" was pressed.

## Session 3 — 18 Oct 2026: a headline that told the wrong story

A reader on Bluesky pointed out that a card read *"NHL Rumors: San Jose Sharks, and the
Philadelphia Flyers"* (nhlrumors.com, 15 Oct). Out of context that says Sharks–Flyers
trade rumor; the article is two separate news items, one per team. Davin didn't want it
fixed now, only captured, so it went into the roadmap as `RM-5` in
`docs/IMPROVEMENT_PLAN.md` (the existing "Roadmap / backlog" section, next free ID after
`RM-4`) rather than a new TODO file.

**What was checked, from the code:** headlines are never rewritten.
`select_cluster_headline()` (`api/app/enrichment/clustering.py:1137`) chooses among the
variants' publisher titles; the RSS path never reads the article body (the classifier sees
title + RSS description only); `trafilatura` body extraction exists only for reader
submissions. So the bug is a publisher's roundup title passed through verbatim.

**Not checked:** the article itself, its RSS description, or how often roundup titles
reach the feed. Those are listed as open questions in the RM-5 entry, with the cheapest
first: if the RSS description already shows two separate items, the classifier could flag
a roundup without fetching anything.

## Session 4 — 21–22 Oct 2026: off Node 20

**Why.** Node's 21 Oct 2026 security release fixed ten CVEs, with patches in 22.23.4,
24.22.1 and 26.12.1. Measured in production: the web container ran **v20.20.2**
(`docker exec sharks-news-aggregator-web-1 node -v`). Node 20 has been end-of-life since
April 2026, so it doesn't get these fixes or any later ones. The advisory says end-of-life
lines are always affected. Exposure is lower than Rummy's: every server-side `fetch` in
`web/app` goes to the internal API (`INTERNAL_API_URL`, `API_BASE_URL`), and the Python
worker does the outside fetching. The main problem was simply the unsupported runtime
behind a public link.

**Change (PR #170, merged as 1fff6ac):**
- `web/Dockerfile`: `node:20-alpine` → `node:22.23.4-alpine`, pinned to an exact patch so
  a security release is a deliberate rebuild.
- `npm install --no-audit --no-fund` (below).
- `.github/workflows/ci.yml`: the `web` job's `node-version: 20` → `22.23.4`. The first
  push left CI testing Node 20 while the Dockerfile said 22, and nobody would have
  noticed while CI was green.

**What went wrong on the way.**
- npm's audit endpoint hung on 22 Oct. Test builds on the Pi finished `npm install`, then
  sat at `silly audit bulk request failed` for minutes. The full trail, including the
  WRONG THEORY that the new Node release's keep-alive fix was to blame (22.23.3 hung the
  same way), is in Hawaiian Rummy's MAKING-OF session 12. Measured: the same install took
  2 s with `--no-audit` and was killed at 45 s with it.
- The first CI run (`39714544049`, Node 20, plain `npm ci`) had its `web` job stuck in
  `Run npm ci` from 03:01:25 UTC and never reached typecheck. That was on a GitHub runner,
  which suggests the hang was on npm's side, not our home connection. The step's log
  wasn't readable while it was running, so this is consistent but not proven. Claude's
  token can't cancel runs (`HTTP 403: Resource not accessible by personal access token`),
  so that run was left for Davin to cancel.
- `main` is protected: the first `gh pr merge` was refused ("base branch policy prohibits
  the merge") while checks were running. After the CI fix, all seven checks passed on
  `2ef366c` (`changes`, `api`, `postgres-tests`, `web`, `docker-build`, `docker-verify`,
  `ci`), and the merge went through.

**Tested before deploy:** a build from the branch on pi5-ai2 (`next build` on 22.23.4,
EXIT 0), run as a throwaway container on the live compose network with the production
`INTERNAL_API_URL` and `PUBLIC_SITE_URL`: `/`, `/about` and `/rss` all 200.

**Deploy (22 Oct ~03:30 UTC):** at `/opt/Sharks-News-Aggregator`, `git pull --ff-only`
to 1fff6ac, then `docker compose -f docker-compose.yml -f docker-compose.pi.yml up -d
--build --no-deps web`. `--no-deps` was deliberate: session 2's web rebuild also recreated
`api`. This time it didn't (api still `Up 13 days`). Build EXIT 0 (`next build` 34.9 s).

**Verified after deploy:** web `node -v` **v22.23.4**, `Ready in 391ms`; on the Pi `/`,
`/about`, `/rss`, `/sitemap.xml` and `/api/health` all 200; `/about` canonical still
`https://wplepla23gjn.nobgp.link/about`; signed-out fetches of the public link from the Mac:
`/`, `/about`, `/rss` and `/sitemap.xml` all 200, with the expected `<title>`.

Not checked: whether Next 14.2.35 behaves differently on Node 22 anywhere the smoke paths
don't reach (admin pages, link submission).

## Session 5 — 26 Dec 2026: Next.js 16, and a pin that kept the news coming

Davin approved upgrading Next.js as part of the home security check. PR #172, merged as `4c15a75`.

**WRONG THEORY: go to Next.js 15.** That was the plan told to Davin. Version 15 gets fixes only until
31 Jan 2027, five weeks away, so the target became 16.5.3 with React 19.

**WRONG THEORY: two critical holes applied to us.** The advisory list names 26 entries for 14.2.35. The two
critical ones didn't fit this site: the image library they need wasn't installed. One high entry, a
server-side request forgery (CVE-2026-44578), did list our version.

**Changed:** Next 14.2.35 → 16.5.3, React 18 → 19, Node 22.23.4 → 22.24.0, `middleware.ts` → `proxy.ts`, awaited
`params` on the player and tag pages, ESLint 9.

**Went wrong on the way.**
- `docker-verify` failed on something else: a fresh API image couldn't reach Redis. kombu 5.7.0 (3 Nov) no
  longer brings `packaging` along. Nobody had rebuilt the API since, so the live site was fine, and the next
  rebuild would have stopped the news. Pinned `kombu==5.6.2`; all seven checks then passed.
- The push was refused: Claude's token may not change workflow files. `ci.yml` still tests on Node 22.23.4
  while the image has 22.24.0, the same mismatch as in session 4, this time known.
- The first side-by-side comparison ran before the test image was built, and proved nothing. Repeated.

**Tested before deploy:** the new build beside the live one on pi5-ai2, 30 addresses. The same answers except
three odd spellings of admin addresses, now 401 instead of 404. Four attempts to get around the admin login:
all 401. Screenshots look the same, no console errors.

**Deployed 13:01 MST** with `--no-deps`, then the database, Redis and backup containers from fresh images.
Live: Next.js 16.5.3 on v22.24.0, ready in 256 ms, PostgreSQL 16.16, Redis 7.4.12. 941 clusters and 4,376 raw
items in the database, a collection run went on seconds after the restart. Signed out at the public address:
`/` 200, `/admin` and `/%61dmin` 401.

Seen, not looked into: the Fear the Fin feed answers 403. Its last stored item is from 7 Dec (UTC), so this is older than the upgrade.

### Later, 26 Dec: the pull requests that had been waiting since July

Six from Dependabot were open. Four were closed: Tailwind 4, ESLint 10 and TypeScript 7 fail the checks, and `eslint-config-next` 16.2.10
is older than what `main` has. The two groups (#102, #165) were rebuilt by Dependabot, and #165 came back as #181.

**#181 can't be installed.** It raises `httpx` to 0.29.0, and `atproto` 0.0.75 wants it below that. pip refuses the whole list. It also raises
`kombu` to 5.7.0, the version pinned away this morning: Dependabot reads a pin as something to raise, not as a decision.
So this change takes the other 14 updates and the whole web group, and tells Dependabot about `kombu`, `celery` and `httpx`.

**Tested on pi5-ai2, old beside new, on throwaway databases:** four pages answer the same, all migrations give the identical
schema (same sha256), a job goes through the queue. Web: `npm audit` 0, lint without errors, types and build fine.
The test suite gives 277 passed, 2 failed on both; my test had the LLM clustering switched off, so CI has the last word there.

- The first migration run failed on old and new alike: my empty database lacked the start scripts from `infra/postgres/init`.

**Merged as #182 and live since 15:25 MST.** Database dump first, the old images kept as `:pre-dec26`. Seven addresses answered with the same
status and the same size before and after. Half an hour later: 66 jobs finished, 6 new articles, only the known
Fear the Fin error.

### Later, 26 Dec: a green pull request that would have lost every title

Dependabot's next one, #183 (`trafilatura` 1.8.0 → 1.12.2, `lxml` 5.1.0 → 5.4.0), passed all checks. Run on 14 real articles, old beside new, the text
came out much the same, and title and date were empty in all 14. No error, no warning. trafilatura 1.12 leaves the metadata out of
its JSON unless asked with `with_metadata=True`. A link sent in through `/submit` would have arrived without a title.

Fixed in `fetch_url_metadata`, with a test that fails without it: 277 tests had passed because none of them looked at the title.

Seen, not changed: the same function reads `description`, a key trafilatura calls `excerpt`. So it has always been empty.

**#186 merged and live since 16:56 MST on 26 Dec**, for the api, worker and beat. Health, API description, front page and feed: same status and same size
before and after. A restart sets the collection timer back to zero, so for the first while the log shows no new collection. That is not a fault.

### Later, 26 Dec: Dependabot had been watching an empty folder

The Docker section of `dependabot.yml` pointed at `/`. The Dockerfiles are in `api/` and `web/`. In 77 pull requests Dependabot never opened one for Docker,
and nothing said so. It came out only when Davin asked how Dependabot is set up.

Pointing it at the right folders is half of it. `python:3.12-slim` has no patch number, so there is nothing to raise: the image changes under
the same name and only a rebuild with a fresh pull brings it in. Now `python:3.12.16-slim`, the version already running. Python 3.13 and later stay out.

### Later, 26 Dec: `atproto` 0.0.76, the first update decided without Davin

Davin approved that small Dependabot updates are tested, merged and put live without asking him. #188 was the first here: `atproto`, the library that posts to Bluesky,
two days old and with "Breaking changes" in its notes (the post's fingerprint is no longer equal to its text). Posting for real is not a test, so a stand-in server took
Bluesky's place: one post with a link card, two hashtags, an accent and an emoji, one plain post, one refused. Old and new sent exactly the same.

- The first comparison also said "same", and meant nothing: both had crashed on missing settings, with the same error text. Read the output before the verdict.

Live since about 21:08 MST. The real Bluesky login works with the new version, and is refused with a wrong password.

## Session 6 — 27 Dec 2026: three games from next week at the top of the feed

Davin reported two things: a Pro Hockey Rumors article on Mike Grier was missing, and the top three stories were empty previews with dates in the future.

**The dates.** The three pages are Inside The Rink's per-game pages, found through Google Alerts. They give no publish date. `extract_published_date`
falls back to the first `<time>` element, and on these pages that is puck drop. The age gate only ever asked "too old?", never "in the future?".
So "Maple Leafs vs. Sharks", collected 26 Dec, was stored as published 2027-01-03 00:00Z and would have stayed on top until then. The title filter knew "how to watch" but not "Start Time, TV & Preview".
Two of the same kind (14 and 16 Dec games) had been through before, unnoticed.

**The missing article.** It was not missed: raw item 33325 was collected at 03:18Z on 28 Dec, nine minutes after publication, and thrown away two seconds later. The title names neither the Sharks nor
a player, and Grier is not in the entity list, because the roster sync covers players only. The LLM had said relevant, HIGH, "the General Manager of the San Jose Sharks". Production runs it
in evaluation mode, so its answer is logged and the keyword check decides.

**Not done: letting the LLM decide.** In the last 30 days it would have added 329 items the keywords rejected. RM-2 in `docs/IMPROVEMENT_PLAN.md` already ruled that out in July, on the same shape of numbers.

**Changed, on the local branch `claude/future-dates-and-previews`, not committed or live:**
- a page date in the future is ignored in favour of the feed's date; a feed date in the future is capped at now;
- a matchup title followed by ": Start Time," counts as a stub;
- "Grier" as a whole word in a title counts as relevant. A name in the code, to be changed when the GM changes.

**Tested on pi5-ai2** in throwaway containers without network, from the live image. That image has no pytest, so a small stand-in runner ran three test files: old code 50 passed and 5 failed (the five new
checks that should fail), new code 55 passed. Replayed on the 4,185 stored titles: the filter newly blocks five, all Inside The Rink game pages, and the Grier rule lets in two that had been rejected.
The full suite and ruff have not run; CI does that.

Seen, not changed: `/api/health` says `degraded: true` because of Fear the Fin (403, 11,000 failed fetches). SF Gate's feed answers 404 but counts zero errors, so health calls it fine. The Mercury News and
Sharks Audio Network feeds also show no errors and no items in the last 30 days; why was not checked.
