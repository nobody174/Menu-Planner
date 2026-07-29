# Backlog — Active

Last updated: 2026-07-28

This file holds only what's still genuinely open. Anything fixed, verified,
built, or decided has been moved to `CHANGELOG.md` (full history) or
`FEATURE_ROADMAP.md` (planned features, Now/Next/Later). A "Recently
resolved" section near the bottom gives one-line pointers into the
changelog for anything closed in the last couple of sessions, so you don't
have to go spelunking for what happened to an ID you remember seeing here
before.

---

## 🚨 LAUNCH BLOCKERS — must resolve before public + paid launch (do NOT skip)

Flagged 2026-07-05 during a legal/compliance check ahead of the planned public launch + paid Patreon tier (69 kr/mo, 7-10 day trial). None of this blocks the current friends-and-family soft launch — this is specifically gating the move to (a) truly public signups and (b) turning on the paywall.

### L1. No privacy policy or terms of service exist anywhere (repo or live site)
- Required before any paid or public launch. You're the data controller (Norway/EEA, GDPR applies); Neon + Resend are both EU-hosted per your confirmation, which simplifies this.
- Needs to cover: what data is collected (email, password hash, household member names/avatars, referral codes, activity log, pantry/recipe data), why (contract/legitimate interest for core functionality), how to request deletion (Danger Zone already covers this, and M1's cascade fix now makes that promise actually true) or access, and that household members' data is entered by the account owner.
- Claude offered to draft both in plain language — not done yet as of this writing.

### L2. Trial-to-paid conversion needs an explicit pre-charge notice
- Norway's Forbrukertilsynet actively enforces against subscriptions that silently convert a free/trial period into a paid one (negative option billing, markedsføringsloven §11).
- Needs: a clear email/in-app reminder before the 7-10 day trial converts to the 69 kr/month charge, not just a UI countdown.

### L3. Cancellation must be self-serve and as easy as signup
- Not yet built (no paywall exists yet). When built, cancellation must live in Settings, not "email us to cancel."

### L4. 14-day right of withdrawal (angrerettloven) for EEA consumers
- Applies to the paid subscription once launched. Needs clear disclosure at signup/payment.

### L5. Tax / business registration timing undecided
- Currently running as an individual (no enkeltpersonforetak). Not a blocker for friends-and-family, but recurring subscription income is taxable from day one regardless of registration status. Decide a real trigger point (e.g. before X paying users or €X/month) rather than leaving it open-ended.

### L6. Confirm Patreon's own creator/refund terms don't conflict with your stated "69 kr/month" terms
- Patreon acts as payment processor and imposes its own refund/payout rules on you as a creator — read these once before publishing your own subscription terms.

**Also discussed, not yet decided:** whether Patreon is the right payment path at all vs. Stripe or another processor (Lemon Squeezy/Paddle also discussed as merchant-of-record options that absorb EU VAT complexity) — worth revisiting once ready to build the actual paywall.

---

## OPEN — technical debt / cleanup (from the 2026-07-07 audit)

**B58. Firefox-only rendering bug: white block at bottom of page — STILL UNRESOLVED**
- Reported by user 2026-07-06: a white block covers the bottom of the page in Firefox; switching to Edge, the page renders correctly. Tested all 4 key pages (dashboard, shopping list, all-recipes, add-recipe) in a real Firefox engine via Playwright MCP at default desktop viewport, a shortened viewport (`100vh` hypothesis), and with the settings dropdown open (`backdrop-filter` hypothesis) - could not reproduce in any of these. Genuinely still open. Next step: whoever saw it originally needs to note the *exact* page, browser window size, and ideally a screenshot - or it surfaces on its own via the Playwright CI suite (B62, shipped) if it's still present and gets hit by one of the 7 test environments on a future push.

---

## OPEN — product ideas, not yet decided (flagged 2026-07-28)

### P1. Recipe categorization review — some "dinner" recipes may not be dinner-worthy
Some recipes currently listed under dinner categories are suspected to actually be light meals / sides / lunch items (sandwiches, small plates, dinner components rather than a full dinner) — worth a pass to recategorize or flag them.

**Open question: how to find candidates systematically.** `time_minutes` was considered and rejected — many legitimately light/quick dishes still take real time to prepare, and some heavier dinners can be fast, so cook time doesn't correlate with "is this a full meal." Current best idea floated: **ingredient count** (e.g. recipes with ~8 or fewer ingredients) as a signal worth investigating, on the theory that very short ingredient lists often indicate a simple side/light dish rather than a full dinner — untested hypothesis, needs validation against the actual recipe data before trusting it (e.g. pull all recipes at or under some ingredient-count threshold and eyeball whether that list is actually mostly light meals, or just simple dinners).

### P2. Auto-import recipe packs for new users — reconsidering the onboarding default
Feedback signal: users don't want to build their own system from an empty/opt-in state — they want the app to arrive "on a plate," fully stocked, and would rather delete/edit what they don't want than actively import packs. Raises the idea of flipping new-user onboarding from opt-in (import packs) to opt-out (everything pre-loaded, learn to remove/edit instead).

**Not decided — real tradeoffs surfaced same session:**
- Auto-importing *all* packs for every new user risks being a lot of recipes dumped on day one (storage/scale question as the pack library grows over time, and possibly overwhelming instead of the empty state being the intimidating part).
- Middle-ground idea floated: pre-load only 1-2 packs by default (enough to feel like a real, varied app rather than the current ~10-recipe rotating sample pack) rather than the full library.
- If that middle ground ships, the existing sample-pack concept may become redundant and could potentially be retired — not decided, just noted as a dependency to reconsider together, not separately.
- Whichever direction is chosen, onboarding/guide copy needs to change to match (currently guides "how to import a pack"; opt-out default would need "how to remove a pack you don't want" and "how to edit a recipe" instead).

---

## OPEN BUGS

### B17. Intermittent relogin / "Oops!" errors — fix shipped, still monitoring
- Fix (persistent 30-day sessions + Postgres `pool_pre_ping`/`pool_recycle`) shipped 2026-07-03. Re-verified at the code level 2026-07-06 (single centralized login point, pool settings correct) - no code-level gaps found, but a live recurrence check needs actual Render log access or more time passing, neither of which is available from here. Still just monitoring.

---

## TESTING CHECKLIST — still open

- [ ] Manual (non-automated) click-test of pantry add/remove on a real device, to fully close out B38 (automated browser control couldn't reliably reproduce the original report either way).
- [ ] Reproduce and fix the Firefox-only white block at the bottom of the page (B58 above) - needs a real Firefox session and exact repro steps from whoever saw it.

---

## Recently resolved (pointers into CHANGELOG.md - not duplicated here)

**2026-07-12 (2) — LO5 (`datetime.utcnow` deprecation), done properly with a real migration:**
- Added `alembic/versions/h7i8j9k0l1m2_make_timestamp_columns_timezone_aware.py` - converts all 13 `datetime.utcnow()`-populated columns across 6 tables (`users`, `households`, `household_members`, `recipes`, `weekly_menus`, `shopping_lists`) from `TIMESTAMP` to `TIMESTAMPTZ` on Postgres (metadata-only reinterpretation, existing naive values tagged as UTC, no row rewrite, no data change). SQLite has no separate tz-aware column type, so the migration is a no-op there by design.
- `database/models.py`: all affected columns now `DateTime(timezone=True)`; added a shared `utcnow()` helper (`datetime.now(timezone.utc)`) used as every column's `default=`/`onupdate=`.
- `core/auth_helpers.py`: the 3 `datetime.utcnow()` call sites converted. The one real comparison (`reset_password()`'s 1-hour token-expiry check) got an explicit guard: SQLite hands back naive datetimes even for values written as UTC-aware (confirmed directly - Postgres would return them aware), so the comparison re-attaches `tzinfo=timezone.utc` when a naive value comes back, before subtracting. This was the one line capable of crashing on naive/aware mismatch - handled explicitly rather than assumed away.
- Verified manually end-to-end (not just the test suite): requested a real password reset, confirmed the stored timestamp round-trips as naive on SQLite as predicted, reset succeeded with a fresh token, and correctly rejected as expired after backdating the timestamp 2 hours - no crash either way.
- Full test suite: 271/272 passing (same single pre-existing unrelated failure, `test_oversized_request_body_rejected` - a rate-limiter-vs-body-size-check ordering issue, not related to this change).
- Display-only sites (`member.joined_at.strftime(...)`, `user.created_at.strftime(...)`, `.order_by(created_at.desc())`) needed no changes - `strftime`/sorting work identically on naive or aware datetimes.

**2026-07-12 (1) — LO2, LO3, LO4, LO6, LO7, LO8 (remainder) + pantry language bug:**
- LO2: added `deployment/decorators.py` (`@login_required`), applied to household_routes.py, auth_routes.py, and the feedback route.
- LO3: deleted the 3 confirmed-dead Pi-era modules (`scheduler.py`, `email_notifier.py`, `to_do_sync.py`), removed unused `MENU_DAYS`, fixed the `HOUSEHPLD` typo.
- LO4: renamed the mismatched Alembic file to match its real revision id (no revision chain values touched).
- LO6: hashed both confirmation *and* reset tokens at rest with sha256 (backlog had assumed reset tokens were already fine - they weren't). Raw token kept only transiently so email links still work.
- LO7: `/health` now runs a real `SELECT 1`, returns 503 if the DB is unreachable instead of always reporting healthy.
- LO8 (remainder): investigated, confirmed moot - the `households/None/` file-fallback path can no longer be reached after the 2026-07-09 B61 cleanup. No code change needed.
- **New bug found and fixed (not from the audit list):** a household on the Norwegian UI adding an unrecognized/custom pantry item (e.g. "fisk") had it silently vanish from their own pantry view - `pantry_item_language()` defaulted every unknown word to `"en"` regardless of which language it was actually typed in, and the Norwegian view only shows `no`/`both`-tagged items. Fixed by defaulting to the household's *current* viewing language instead of hardcoding `"en"` (`core/household_paths.py` + the 3 call sites in `pantry_category_routes.py`/`flask_app.py`). Verified live: custom words now show correctly in the language they were added in.
- **Known, accepted limitation (not a bug):** custom/unrecognized pantry words are never translated (no dictionary exists for arbitrary free text) - they now show correctly in the language they were added in, and untranslated-as-is in the other language too. Only a real gap for mixed-language households (one member Norwegian UI, another English UI) sharing a pantry. Decided 2026-07-12: not worth building translation infra pre-emptively - revisit only if an actual mixed-language household reports it.
- Full test suite: 271/272 passing (1 pre-existing unrelated failure, `test_oversized_request_body_rejected`).
- LO5 deferred - see its own entry above, needs a DB migration first.

**2026-07-07 (2) — comprehensive audit + same-day fix pass:** C1 (shopping export broken in prod), H1 (SECRET_KEY fallback), H2 (rate limiting), H3 (`/themes` 500), M1 (account deletion cascades), M2 (category tombstone JSONB), M4 (silent write-failure swallowing), M5 (HTML errors to JSON clients), M6 (per-request caching), M7 (login enumeration), LO1 (body size cap), LO8 (2 of 3 items), B56 (missing DB indexes), B57 (blueprint split), B59 (route test coverage), B60 (dead code).

**2026-07-07 (1) — QA/production-readiness pass:** B53 (silent partial menu generation), B54 (CI vuln scan not gating), B55 (All Recipes empty search state), B60 (dead code, same fix as above), B63 (SQLite concurrency bug, live-affecting), B65 (All Recipes mobile layout never collapsed), B66 (Import Recipe Packs wrong link), B67 (auto-tags missing GitHub Releases), B68 (non-deterministic e2e seed data). B62 (Playwright MCP + CI suite) shipped same session. B64 (marketing videos) decided against, kept originals.

**2026-07-08 (1) — Security Hardening PR:** M8 (missing CSP header - the one real gap left after H2/M7/LO1 were found already done).

**2026-07-08 (2) — bookkeeping cleanup:** this file renamed from `BACKLOG_2026-07-01.md` → `BACKLOG.md` (it's a living document, not a dated snapshot); backfilled two missing CHANGELOG entries for 2026-07-07's work, which had never been written up there; trimmed this file down to open items only, per its own stated contract.

**2026-07-09 (1) — M3 (deployment split-brain):** confirmed Render actually runs the native Python buildpack (`Procfile` + `runtime.txt`), never the Dockerfile - deleted `Dockerfile`, `docker-compose.yml`, `docker-entrypoint.sh`, `.dockerignore`, and the CI "Build Docker Image" job/required check entirely, rather than keeping them as an unused smoke test. `Procfile` is now the only deployment definition.

**2026-07-09 (2)+(3) — B61 (dual storage) fully resolved:** verified production clean via Neon (exactly 3 households, all DB rows) + confirmed no persistent Disk on Render (filesystem resets every deploy, so a file-only household couldn't have survived to exist) - no Shell access needed after all. Fixed two real bugs found along the way (`/shopping` was reading a stale reseeded pantry file and a recipes file real households never write to, instead of the DB). Made `menu_generator.py` stop creating a household file directory on every single menu generation. Deleted 11 fully-dead functions and every remaining file-fallback branch. New gap found and deliberately left open: imported-pack display metadata was never wired to the DB at all (see the open item above).

**2026-07-09 (2) — B61 (partial):** pantry's redundant per-household seed-file round-trip fixed (see B61 entry above for full detail) - the remaining file-fallback branches are still open, genuinely blocked on production DB verification via the new `scripts/verify_no_file_only_households.py`.

**2026-07-09 (5) — imported-pack display metadata (B61 follow-up):** wired `deployment/routes/recipe_pack_routes.py` to the `imported_packs` DB column via three new `deployment/app_core.py` wrapper functions, matching the existing categories pattern. Deleted the now-orphaned file functions from `core/household_paths.py`. New tests confirm the metadata survives a fresh DB session, not just the request that wrote it.

**2026-07-09 (6) — B57 follow-up (near-duplicate swap/reroll):** extracted the ~35-line recipe-field-derivation block (bilingual title/subtitle, protein type, image URL) that `/api/swap-recipe` and `/api/reroll-recipe` each duplicated into a shared `_apply_recipe_to_dinner_slot()` helper in `deployment/routes/menu_routes.py` - the exact class of logic that caused the real B35 bug when two copies drifted apart. Left the `locked_household()` boilerplate and the (differently-shaped) response-building duplicated deliberately - lower value, higher restructuring risk. File shrank from 584 to 562 lines; full suite green throughout (272/272), including the existing swap/reroll behavioral tests.

**Process note:** the prior two sessions' write-ups lived entirely in this file as inline "RESOLVED" notes and were never actually moved to `CHANGELOG.md` or trimmed out here, despite this file's own header saying that's the contract. If you're picking this file up cold, trust the code over any status text you find - grep for the actual function/pattern before assuming a note is current.
