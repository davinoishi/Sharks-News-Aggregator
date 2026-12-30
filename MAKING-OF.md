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

### Later, 27 Dec: live

Davin said yes. PR #189, merged as `bafbd00`; the full suite passed on Postgres and ruff was clean (`web` and `docker-build` skipped, nothing of theirs changed). Live on pi5-ai2 since 22:08 MST for the api, worker and beat.

- The first push failed: a plain shell on ai-workers has no GitHub login, on purpose. The route is a stored token given to one noBGP command at a time ("GitHub on AI-Workers" in the bos-records README). Read that before pushing.
- The cleanup's match list was printed before it ran: the same five Inside The Rink pages as in the replay, nothing else. It deleted 5 items and 3 clusters.
- Raw item 33325 was run again by hand, because a rejected item is never looked at twice. The Grier article is story 7279, fifth in the public feed at 22:09 MST.

After the scheduled collection at 22:18 MST: 18 sources fetched, Fear the Fin the only error, no story dated in the future. Not seen yet: a new Inside The Rink page being caught on arrival.

### Later, 27 Dec: four sources retired

Davin's decision: the four sources that deliver nothing go. Set to `rejected` in the live database at 22:22 MST, not deleted, because deleting a source also deletes its articles (Fear the Fin still has 8 stored).
Active feeds 19 → 15, and `/api/health` went from `degraded: true` to `false`.

Why each was silent: Fear the Fin and The Mercury News answer 403, SF Gate 404. **Sharks Audio Network was never dead:** 2,465 episodes, the newest from that morning, and not one has a `<link>`, only the audio file.
Ingest drops entries without a link and says nothing. The report to Davin had called it a source that delivers nothing, which was true and pointed the wrong way.

Still open: a 403 or 404 counts as a success with zero items whenever the error page happens to parse. Only Fear the Fin's page did not, so only Fear the Fin ever showed up in the health check.
README source list corrected; it also still named NHL.com and Yahoo, both rejected long ago. `initial_sources.csv` is unchanged, so a fresh install would add three of the four again.

### Later, 27 Dec: looking for new sources, and finding we already had them

Davin asked for a search for unused sources, with Codex and Antigravity searching too. Three lists: Claude (web search plus the feeds tested from pi5-ai2), Codex (live web search, could not open raw feeds), Gemini
(`ask-gemini` has its tools switched off, so names from memory; 16 of 20 without an address, by its own count).

**WRONG THEORY: a good site without a direct feed is coverage we miss.** Each working feed's last 14 days were compared with the stored items by address and title. Already collected through SportSpyder or
Google Alerts: The Hockey News Sharks 28 of 28, The Athletic Sharks 4 of 4, Sharks Hockey Digest 9 of 10, Inside The Rink 7 of 7, Sports Radio Service 5 of 5, The Macklin Years 3 of 4, Locked On Sharks 14 of 15 (the 15th was 37 minutes old).
The Fin Factor podcast looked new, 0 of 3, until its titles turned up in the YouTube items with "(Ep 311)" behind them.

**Really new: one.** The Teal Triangle, a Substack Codex found: 3 posts in 14 days, none collected. Its titles ("The Teal Week That Was.") would fail the keyword check, so it needs `skip_relevance_check`.

What a direct feed does buy: speed (median delay now 12 to 76 minutes) and not depending on two aggregators, which bring 1,966 of the 2,183 stories of the last 30 days, 90%.

- The Hockey News feed is named in the head of its own Sharks page, `https://thehockeynews.com/rss/NHLSJS/full`. The guessed addresses gave 404 and 410. Codex and web search both called it unknown.
- Dead or silent: the Barracuda's Bluesky account (last post Jan 2025), The Shark Head (2023), Markerzone's feed (nothing in 14 days). Reddit answered 404 and 429. No feed found for sjbarracuda.com.
- The first overlap run hung in one of Claude's own regular expressions on a large page and was stopped.

Nothing was added to the live site.

### Later, 27 Dec: six feeds added

Davin's choice. Live since 22:40 MST as sources 34 to 39: The Teal Triangle, The Hockey News Sharks, The Athletic Sharks, Sharks Hockey Digest, The Macklin Years, Sports Radio Service Sharks. Active feeds 15 → 21.
Five skip the keyword check, like the older Sharks-only sources. The Athletic keeps it: 7 of its 11 pieces from the last 14 days were league-wide.

- The first insert failed and saved nothing. SQLAlchemy put all six in one statement and cast to `sourcecategory`; the database type is `source_category`. Plain SQL with the right cast worked.
- First run, no errors: 6 items, 3 of them stories (two from The Teal Triangle, one from Sharks Hockey Digest). The other 3 were old "How to watch" pages from The Athletic, caught as stubs. The other three feeds brought nothing new,
  as measured: everything in them was already stored.
- The Sharks Hockey Digest story is about the Sea Lions, San Jose's women's team. San Jose Hockey Now already brings those in, so it was left.

## Session 7 — 28 Dec 2026: an iOS app, scoped and dropped

T-381 (split from idea-bank task T-021 on 27 Dec) asked to take Sharks News to native iOS. Davin asked only for the decisions, not the build.
Claude listed eight groups of decisions from `docs/PRODUCT.md` and the README: why an app at all (push, "new since I last looked", widget) versus ntfy or an installable website;
personal build or App Store (rule 4.2 on thin wrappers, rule 5.2 on the "Sharks" name); SwiftUI, wrapper, React Native or website; version 1 scope;
the API as a contract that installed apps freeze; the `wplepla23gjn.nobgp.link` tunnel hostname baked into a binary; privacy and push device IDs; yearly Xcode upkeep.

- Assumed, and wrong: that the US$99 Apple developer account might still be needed. Davin already has it, for the bus game.
- Decision: won't do. T-381 closed as won't do on 28 Dec. Nothing was built and no code changed.

## Session 8 — 29 Dec 2026: the six new feeds after a day and a half

The check booked on 27 Dec (T-380). Read-only on pi5-ai2, from 22:41 MST on 27 Dec to about 12:45 MST on 29 Dec.

**Fetching: clean.** 228 fetches of each of the six feeds, and no failed fetch or ingest error in the worker log for any source. An error count of zero proves nothing here, because a 403 whose page parses counts as a success (T-377), so the
log was searched for the "httpx fetch failed" line instead. The same search finds the 403s and 404 of Fear the Fin, The Mercury News and SF Gate from before they were retired. Each feed was also opened from the worker: 200, with 5 to 200 entries, all with links.

- WRONG THEORY, for a minute: Sports Radio Service is blocked. It answered 403 to a test that called itself a browser. With the app's own name, `SharksNewsAggregator/1.0`, it answers 200 with 5 entries.

**What they brought:** 13 items, 9 of them stories: Sharks Hockey Digest 4, The Teal Triangle 2, The Hockey News, The Macklin Years and Sports Radio Service 1 each, The Athletic 0. In the same time Google Alerts brought 73 stories and SportSpyder 64.
The Athletic's 4 were three old "How to watch" pages, caught as stubs, and one league-wide piece, stopped by the keyword check as intended.

**Duplicates: one.** No address was stored twice. But the Sea Lions' win of 27 Dec is two stories, 7272 (San Jose Hockey Now) and 7293 (Sharks Hockey Digest). No Sea Lions player is in the entity list, so there is little to match on. Judged the same game from the titles.

**Off-topic: none of the 9.** Two are about the Sea Lions and two about the Barracuda, all San Jose teams.

**Found on the way, not from the new feeds: stories that vanish.** Raw items 33523 ("Sharks End Over Two Year Long Shutout Drought") and 33612 are stored but belong to no story, so the site never shows them. The LLM answered `tags=['Game', 'Game']`.
`openrouter.py` keeps the repeat, `add_cluster_tag_associations` asks the database whether the tag is there, and with `autoflush=False` the first copy is not there yet. Both are added, `cluster_tags_cluster_id_tag_id_key` refuses, and the story is rolled back.
A third `['Game', 'Game']` did no harm; presumably its story already had the tag. 15 items since 29 Nov have no story. Only these two are proven to have this cause; the older logs are gone. Not fixed; it has its own task.

README's "21 active feeds" was counted again in the live database: 22 approved sources, less the internal User Submissions one.

### Later, 29 Dec: docs merged, and the vanishing stories fixed on a branch

PR #190 (README and this file, sessions 6 to 8) merged as `82f3f64`; the checkout on pi5-ai2 is at that commit, containers untouched.

The fix for the repeated tag (T-404) is on the local branch `claude/repeated-tags`, **not pushed or live**: `openrouter.py` keeps the first of each tag, and `add_cluster_tag_associations` does the same to whatever list it gets.

- Why no test caught it: the shared Postgres test session has autoflush on, production has it off. With it on, the "is it there already?" query writes the first copy and finds it. The new test turns it off.
- The first run of the new test failed on the fixed code too, for another reason: with no "Game" tag in an empty database, the function calls `Tag.make_slug`, which does not exist (`Entity` has one, `Tag` does not). Never reached live, because all 12 tags are there.
  Left as it is. The test now adds the tag first, as in production.
- Tested on pi5-ai2 in throwaway containers without network: the live image, an empty Postgres 16, a small stand-in for pytest, two test files. Old code 46 passed and 3 failed: the three new checks, two of them with the live `UniqueViolation`. New code 49 passed.
  The full suite and ruff have not run; CI does that.

### Later, 29 Dec: the repeated-tag fix is live

Davin said yes. PR #191, merged as `a100a0c` after the full suite passed on Postgres; api, worker and beat rebuilt on pi5-ai2 at 12:59 MST. First collection at 13:09: 21 feeds fetched, no errors, one new story saved. The rollback images were removed after that.
Not seen yet: a repeated tag arriving on the live site and surviving.

**WRONG THEORY: re-run the lost items and they fall into place.** Two things were wrong with it.
- Running enrichment again would fail. The article row is saved before the step that crashed, and its address must be unique. The stored article has to be handed to `match_or_create_cluster` directly.
- Only 1 of the 2 shutout items had a story to join. A dry run of all 15, rolled back, gave 4 that join a story and 11 that start a new one. The Bluesky job posts any active story it has not posted yet, however old, so filling the gaps would have sent
  November game recaps out as news.

So one was attached: The Hockey News' "Sharks End Over Two Year Long Shutout Drought", now the second source of story 7334, which was already on Bluesky. The other 14 were left without a story: a YouTube Short on the same shutout and 13 items from 28 Nov to 23 Dec.

### Later, 29 Dec: a tag missing from the database (T-405)

`add_cluster_tag_associations` was meant to create a tag it can't find, but called `Tag.make_slug`, which never existed. Now it does, with the same rule as `Entity.make_slug`. On the branch `claude/tag-make-slug`, not live when this was written.

- WRONG THEORY, from earlier today: the bug never matters, because all 12 tags are there. True on the live site only. The starting list in `infra/postgres/init/001_init.sql` has 11, without Opinion, and no migration adds it, so on a fresh install the first
  article tagged Opinion would have been lost. Live has had an Opinion row since 12 May, with no colour; how it got there was not found.
- Tested as before, in throwaway containers on pi5-ai2: old code 49 passed and 1 failed (the new check, `AttributeError`), new code 50 passed.

## Session 9 — 29 Dec 2026: no backup, but a rebuild that works

The question was how to get the database off the Pi (T-125). Davin's answer: don't. The only reason for a backup was to stop a rebuilt app from reposting old stories, and the Bluesky account already shows what was posted.

**Checked before agreeing.** The public Bluesky API returned the last 800 posts, each with its article link. But an empty database would have reposted: `post_new_clusters` only looks in its own table and has no age limit.

**What changed** (branch `claude/rebuild-without-reposts`, not live when this was written):
- With no posts of its own on record, the app reads the date of the account's newest post, keeps it in `site_metrics`, and never posts a story with an article from before it. If Bluesky can't be read, it posts nothing.
- `initial_sources.csv` now lists the 21 live feeds. It had 9 of them, plus 8 that were dropped.
- `infra/postgres/init/003_add_cluster_game_identifier.sql`, and a test that compares the models with what a fresh install creates.

**WRONG THEORY: the story's own date will do.** The first version compared `first_seen_at`. That is the date of the article that created the story, and an older one can join later: 69 of the 965 live stories have an article older than their
`first_seen_at`. The function that would have corrected it, `attach_variant_to_cluster`, is never called. The rule now looks at the articles.

**WRONG THEORY: two small changes are enough.** A rehearsal on an empty database, built the way compose does it, collected all 21 feeds and could not store one story: `column clusters.game_identifier does not exist`. The column is in the model and on the live
site, but not in the setup SQL, and the Alembic baseline skips tables that already exist. Any real rebuild since that column was added would have failed.

Two more that only a rebuild would have shown:
- The documented import command read `/app/../initial_sources.csv`, which is not in the image.
- The importer could not set `skip_relevance_check` (10 feeds) or `description_unreliable` (Google Alerts). Both are CSV columns now.

**The rehearsal, second run** (throwaway containers on pi5-ai2, live feeds, signed-out Bluesky reads, a recorder in place of posting, LLM off so rules only): 188 articles, 51 stories. The old rule would have posted 49. The new one posted 1, an article the live site
did not have yet. With the LLM on, the numbers will differ.

**Tests:** 11 new, all pass. On the old code the 3 reposting cases, the "Bluesky can't be read" case and the schema test fail. The full suite and ruff had not run when this was written; CI does that.

Not solved: `.env` exists only on the Pi, as far as I know, so a rebuild means entering or reissuing its keys.

> **The lesson:** a rebuild plan nobody has run is a guess. The first run of this one failed at the first story.
