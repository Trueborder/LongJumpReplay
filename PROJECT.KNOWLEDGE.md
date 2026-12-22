# Long Jump Replay — Project Knowledge

## EconomySuite bridge CPU execution boundary (2026-11-03)

- The user approved a free-plan SQLite Durable Object coordinator to address recurring shared API CPU-limit failures. The exact signed POST main poll, staff poll and player snapshot sync routes execute in `EconomyBridgeCoordinator`, named `pantheon` for the existing single game server. Existing host/product guards run in the front Worker before forwarding the unchanged signed envelope; production fails closed if the binding is missing.
- A bounded FIFO permits one active request and eight waiters with a five-second wait deadline. Only scheduling is transient; all signatures/timestamps, D1 nonces, backoff, permissions, snapshots, pending operations and durable acknowledgments retain their existing ownership and handler. No game database or D1 schema move. Other bridge routes, account APIs and web assets keep existing routing.
- Class migration `economy-bridge-coordinator-v1` creates the SQLite-backed namespace; no paid subscription change. Initial live front poll CPU is 0–1 ms. Player snapshot sync was subsequently included after a live 16 ms front-Worker sample exposed remaining CPU-limit risk. Tests/releases and measured verification limits: `licensing-api/docs/codex/CPU_COORDINATOR_2026-11-03.md`. Preserve databases and the namespace on code rollback. Daily-alert resolution still requires a representative 24-hour post-release observation.


## PANTHEON D1 write-budget incident (2026-10-21)

- Owner reported Cloudflare's 100,000 daily row-write limit email and chose to wait for the midnight UTC reset (02:00 Prague), not upgrade billing. Static page HTTP success is not evidence that authentication or mutations work during a quota block. Map HTTP 404 is a separate upstream issue.
- EconomySuite bridge v2 bundles public and tournament snapshots into one signed ten-second poll; plugin player exports run once a minute. Accepted bridge messages retain HMAC, time bounds and unique persisted nonces. Financial ACK/pairing endpoints are not throttled. Rejected repeated heartbeats perform only reads and return 429/Retry-After before nonce insertion; legacy separate heartbeats are limited to twenty seconds. Public freshness remains thirty seconds; tournament freshness is forty-five seconds.
- Worker capability updates and identical saved player snapshots use conditional SQL; unchanged player snapshots get a five-minute timestamp refresh. EconomySuite-only authenticated session activity touches are at most once per five minutes. LongJumpReplay session semantics and all payment/reward idempotency remain unchanged. This reduces waste, not a guarantee that any player count fits Free quotas; read limits and actual account-wide usage still need monitoring.
- Authenticated read polling uses a native Workers RateLimit binding (90/minute per edge location and account) rather than updating a D1 counter. Mutations and login retain their existing durable D1 limits. Missing binding falls back to the old limiter; generated production binding types are committed. Approximate local rate limiting is not a strict global financial quota. Explicit refresh exports bypass unchanged-snapshot suppression, including pending legacy refresh operations.
- Focused Miniflare ownership, payment/refund, replay, public snapshot and tournament tests pass (50/50 with --testTimeout=30000); original 5s harness timeout was too short for three tests on this machine. TypeScript passes. No production database migration, stored secret, DNS, paid-plan change, real payment or refund was performed.
- Deployed Worker version `f3bace8d-8c81-4e23-abe0-cce75caf1ef9`, including the native read limiter and explicit refresh handling. Post-deployment anonymous public API is available; successful authenticated writes after the reset are not yet verified. Plugin/pack installation and Paper runtime remain separate from this web deployment.

## PANTHEON player journey, discovery and recovery (2026-10-21)

- Implemented the approved follow-up across homepage, account and the separate PantheonWiki checkout: explicit joining/registration/linking steps; a new `/zacni-tady` guide and matching authentication help; read-only overview suggestions from real player snapshots; ranked wiki search with clean previews and related guides; responsive, keyboard, dark-theme and feedback refinements. Preserve all original wiki slugs/Markdown exports and the existing game-authoritative pairing, rewards, purchases and tournament authorization.
- The overview leads with next steps before the separate web daily reward. It shows incomplete version-2 quests only from a recent connected snapshot, exact next-level XP from the existing level formula, a first-job prompt where relevant and a tournament link only from fresh REGISTRATION data. Stale progress is labelled as saved; no reward/unlock requirement, active event or eligibility is invented. Focused links are preserved during suggestion refreshes. Unlinked accounts see the linking process before reward promotion; PIN and website password are explicitly separate.
- Public summary adds bounded `availability` states (live/waiting/disabled/stale), uses no-store at the API and retains the homepage's ten-second edge cache. The homepage expires its own fresh view at the 30-second boundary, recovers on visibility/network return, and offers a bounded manual status check with a dated last-update label. Never turn missing bridge data into an asserted game-server outage.
- Read-only production diagnostics found export enabled and public/main bridge timestamps stopping together. The owner confirmed the server was intentionally stopped and authorized a temporary start. Exaroton start restored real fresh snapshots (Java 1.21.11, capacity 20, zero players), and production browser showed online with zero players. No plugin replacement, migration, secret, DNS or financial/gameplay mutation was required. Exaroton was then observed Offline again; the public feed correctly returned to stale. No player login or active tournament/community event was claimed from this test.
- Validation before the owner's test-scope correction: 152 website tests, 100 Worker tests, TypeScript, 11 wiki tests, builds and three deployment dry runs pass; the authentication-wrapper test also passes after its final presentation change. Subsequent checks are Pantheon-only. At the owner's explicit request, stop LJR desktop/full-repository test runs for Pantheon tasks; the running pytest was interrupted and no complete LJR suite result is claimed.
- Isolated labelled browser fixtures cover 12 homepage/wiki/account light/dark desktop/mobile states and six interaction/recovery flows, plus account tables/forms, rank dialogs/Escape and authentication surfaces. No fixture mutations reach production. Impeccable findings in inherited base CSS are assessed against final shared-token overrides; semantic reward/token colors remain intentional. Production checks match 31 assets, 20 page responses, Markdown export, legacy redirect, private API 401 and the real live feed. Reports/screenshots are in untracked `outputs/pantheon-journey-20261021/`.
- Deployed versions: homepage `3136ea1a-0763-4717-83a9-b5128f319e89`, account `2417f4b2-c6db-4b42-aea3-792809fe14e0`, wiki `7cd64405-e542-4ea9-b049-92be534316ee`. Shared asset synchronization remains `node website/scripts/sync-pantheon-design.mjs --wiki C:/Users/xpisa/PROJECTS/PantheonWiki` followed by `--check`.

## Unified PANTHEON frontend and theme preference (2026-10-21)

- The homepage, standalone wiki and player account now share self-hosted Chivo, the temple mark, stone/charcoal/moss surfaces and semantic colors. Homepage composition, wiki reading layout, portal operations, CZ/EN copy, game previews, disabled-action explanations and existing authentication/payment behavior remain intact. Only Pantheon login/register responses receive the presentation wrapper; unrelated LJR login stays unchanged.
- Canonical assets are `website/shared/pantheon`; synchronization and deployment are documented in `website/shared/README.md`. Run `node website/scripts/sync-pantheon-design.mjs --wiki C:/Users/xpisa/PROJECTS/PantheonWiki`, then `--check`. Homepage builds copy directly; account and wiki commit mirrors. Site-specific adapters own layout. No framework, database migration, server restart or DNS change is required.
- Native Light / Dark / System selectors are available in desktop headers and mobile navigation (also authentication forms). System is the default and follows OS changes. The non-sensitive `pantheon-theme` parent-domain cookie shares preference across Pantheon sites, with local-storage fallback and focus/pageshow resynchronization. Restricted storage is tolerated; no account information is stored in the preference. Early bootstrap precedes CSS; unrelated hosts require explicit preview opt-in.
- Validation: all 146 website tests, 100 sequential Worker tests, TypeScript, eight wiki tests, builds and deployment dry runs pass. Seven new theme tests cover OS following, persistence, cookie precedence, language, blocked storage, site isolation and byte-identical mirrors; a real HTMLRewriter test preserves authentication form fields/status/cache headers. Synthetic source self-test passes. Full Python pytest stopped producing progress after 182 passing dots and was interrupted; no full desktop-suite or hardware/EXE validation is claimed.
- Browser review covered desktop/mobile light/dark layouts, menu/Escape/theme controls, wiki reading, anonymous login/register previews and read-only authenticated dashboard/tournament-admin views. The live homepage-to-wiki-to-account flow preserves the chosen theme. Final live checks verify 21 byte-matched shared/adapter assets, eight page responses, legacy wiki redirect, anonymous private API 401 and LJR isolation. The public status feed remains stale and honestly unavailable. Evidence is in untracked `outputs/pantheon-unified-20261020/`.
- Production versions: homepage `86f5457a-52c1-462d-a464-60292ec36123`, account `32000fcb-79ce-4421-b90b-b726c2571178`, wiki `5246ac53-f414-4c96-a9b4-ba960f5223ca`. Shared theme/adapter URLs carry a release query to refresh cached styling. No real reward, purchase or tournament mutation was performed for verification.

## PANTHEON monumental homepage redesign (2026-10-20)

- Replaced the homepage's dark/gold template with a large Chivo wordmark, warm stone/charcoal surfaces, a moss copy-address action, a panoramic illustration, text-led feature routes, a live bulletin, a vertical joining guide, community/account sections and an inverse wordmark footer. CZ/EN content, routes, account/wiki/map/legal destinations, native disclosures, clipboard fallback, language anchors and public-data freshness rules remain. Stale status now says unavailable rather than implying that the game server is offline.
- The configured `web_designer` implemented the first frontend pass using the installed Taste Skill, Impeccable and Emil guidance. `website/pantheon/PRODUCT.md` records preserved product facts; `DESIGN.md` records the selected name-as-monument direction. Chivo is self-hosted with its original OFL. The existing artwork remains explicitly illustrative, never a server screenshot. No new framework or runtime dependency, backend, game plugin, server restart, DNS change, or account-portal redesign is involved.
- Validation: all 139 website tests, module syntax, build, deployment dry run and synthetic source self-test pass. Chrome checked mobile/desktop, copied-success feedback, menu/Escape, FAQ, language-with-anchor preservation, font loading and zero horizontal overflow. Local labelled fixtures exercised active tournament/community progress and real zero-player handling; no synthetic data was sent to production. Full Python pytest again stopped making progress after 48 passing tests and was interrupted; no full desktop-suite pass or hardware/EXE verification is claimed.
- Impeccable's source detector returned no findings. Taste Skill's browser scan found and helped fix small captions and long headings; its final scan has no failures with explicit allowances for purposeful manual steps/dividers, the single supplied illustration, restrained motion, and false eyebrow detection of preceding feature links. No video or decorative scroll motion was added merely to satisfy those heuristics. Reports and before/after browser captures are in the untracked `outputs/pantheon-redesign-20261020/` task folder.
- Deployed only `pantheon-home`, version `f25beacc-8f40-49b5-ac39-4431b86f7188`. Production CZ/EN HTML, CSS, JS, content and Chivo return 200 with correct content types and byte-exact local matches. Live Chrome shows the redesign with no captured console errors. `/api/status` currently returns `fresh:false`; export freshness is a separate existing server condition, not fabricated as online/offline. Minecraft SRV/DNS and other project sites remain unchanged.

## PANTHEON production homepage cutover (2026-10-20)

- Supersedes the pending-cutover status below. Owner installed EconomySuite 2.46.2 and restarted; repeated real signed public snapshots advance and return fresh:true, Java 1.21.11, capacity 20. No active tournament/community event was present. Homepage now runs on https://pantheon.tomaspisar.cz/ and /en/, Worker version 002f4763-c589-4cd8-883c-bae73e113e0d.
- Backed up exact DNS before replacing only the root DNS-only Exaroton CNAME with the homepage's managed custom-domain record. The independent _minecraft._tcp CNAME to Exaroton, flattening=false, record ID and modification date remain unchanged. Never hardcode its transient IP/port. Rollback instructions are in website/pantheon/README.md.
- Homepage's fixed anonymous summary GET now uses PUBLIC_API service binding to longjumpreplay-licensing-production with no forwarded user headers. Cloudflare rejects redirect:error at runtime; use redirect:manual and reject non-2xx. Added regression test. Existing backend/private routes, DNS for account/wiki/map and plugin are unchanged.
- Validation: 139 website tests pass; HTTPS CZ/EN/status/account/wiki/map 200; Chrome displays real online status. Client polling bypasses browser cache and all status responses are no-store, while internal Cache API retains its ten-second TTL. Minecraft protocol status handshake using dynamic SRV passed both before and after cutover. This is not an authenticated Minecraft client login. No active Paper event or 30-player test was performed, and no additional restart was issued.

## PANTHEON public homepage and aggregate export (2026-10-20)

- Independent static CZ/EN homepage source is `website/pantheon`, using Barlow, self-hosted licensed fonts, original imagegen temple artwork, dark/gold design and restrained CSS motion. Build from that directory with `node build.mjs`; invoke the existing licensing-api Wrangler binary there. Do not deploy it using the main public-site config. Preview `https://pantheon-home.xpisar10.workers.dev/` is noindex; existing account/wiki appearance is untouched.
- Account API adds exact anonymous GET `/api/economysuite/public/summary` and signed `/bridge/public/sync`, with an idempotent bounded public allowlist separate from authenticated snapshots. Sole additive migration 0010 adds one current-snapshot table. A private ignored D1 backup was made first; FK check is clean. Public counts respect administrator presence policy. No names/UUIDs/accounts/inventories/catalogue/admin operations are public.
- Independent homepage `/api/status` pins the public API, sends no cookies, caches ten seconds and refuses redirects. Browser polling is visible-only, every 15 seconds; data older than 30 seconds is unavailable, never a fabricated offline/zero-player claim. Community title/progress/goal/deadline and tournament phase/count/format/reward summary are supported, with registration/details kept in the account portal.
- Published homepage version `7164814a-6de1-49c4-96a0-833edf0299a3` and account/API `33b1904d-38dd-409b-a898-99bc32554409`. Current endpoints truthfully return fresh:false because the owner chose to install EconomySuite 2.46.2 and restart personally. No server installation/restart or root DNS cutover was performed. Preserve the independent `_minecraft._tcp.pantheon.tomaspisar.cz` CNAME to Exaroton when later replacing the root web CNAME; never fix Exaroton's IP/port. Detailed cutover/rollback is in the homepage README.
- Validation: 137 website tests, 99 Worker tests, TypeScript/dry runs, signed sync/privacy/stale-data tests, desktop and 390px Chrome, clipboard/menu/Escape/language anchor checks and no console errors. Java: 615 pass with the two pre-existing Paper-registry-only Orders cases explicitly excluded outside repository configuration (initial full run: 617 with those two failures). No real Paper/production-export/Minecraft-client connection is claimed. Task outputs contain JAR/checksum, DNS backup and screenshot; never commit the private D1 backup.

## Tournament automatic admin synchronization (2026-10-20)

- Supersedes the explicit-refresh behavior described below. Existing two-second polling now rebuilds admin controls when real snapshot/operation state changes, updates revision stamps automatically, and preserves unrelated dirty form values, selected workspace, disclosure state, focus and scroll. Drafts never cross tournament IDs or server instances; a successfully submitted form takes the confirmed server value.
- Mutation buttons stay grey with the existing reduced-motion-aware inline spinner until their operation is acknowledged by the game server and synchronized data arrives, not merely until HTTP acceptance. Other mutation controls remain disabled while waiting. Failures/timeouts explain the outcome without automatic resubmission; the original idempotency ID is retained after uncertain network delivery.
- Disabled state now includes form inputs, selectors and catalogue filters, with the existing accessible explanatory hints. Pause/resume availability follows the tournament phase. No backend/schema, reward, authentication, Minecraft JAR or server restart changes are required.
- Validation: 133 website tests, JS syntax and production dry-run checks; local Chrome verified grey spinner during a delayed game acknowledgment, automatic re-enabling, preservation of an unrelated unsaved draft, and automatic locking of rule fields after a phase change. No production tournament mutation is used for browser verification.
- Deployed account Worker/assets version `8d6703c6-be22-4838-bfc6-0c44ccede12a`. Public JS/CSS return HTTP 200 with exact local-source matches; authenticated production Chrome shows phase-appropriate disabled inputs and no console errors. A production screenshot is saved in the task output folder, outside Git. Production mutation/real Paper acknowledgment remains untested; the delayed acknowledgment test uses a local fixture.

## Tournament action colours and disabled reasons (2026-10-20)

- Tournament/player/admin disabled buttons get a focusable, touch-clickable explanation wrapper while retaining the native disabled button. Hover/focus/tap shows a Czech/English reason, Escape dismisses. Hints cover offline synchronization, stale revision, missing setup, locked registration, first/last seed, missing substitute, empty prizes/presets/search and pending matches. Hints live in the document body (not transformed animated panels), are viewport-clamped and are removed when their owning control disappears. Existing polls update explanations without a new timer. Stale forms are blocked until explicit refresh; draft fields remain intact.
- Action colours follow meaning without relying on colour alone: red cancellation/removal, yellow caution/coins, pink tokens, green creation/addition/recovery, blue settings and purple reward catalogue/announcements. Currency selection updates the action label and colour immediately. Native backend authorization and confirmations remain unchanged.
- Validation: all 129 website tests pass. In-app-browser DOM checks confirmed locked-rule explanation, zero disabled controls without reasons and computed red/yellow/green/pink colours. Chrome was unavailable; screenshot capture in the in-app browser timed out, so no screenshot/pixel review is claimed. No production tournament mutation, schema or Minecraft-server change is part of this web-only update.

## Tournament reward suggestions and session-only administration (2026-10-20)

- Reward search now shows up to eight concrete catalogue suggestions inline, with item name, amount and category. It normalizes Czech accents/case and matches all search words; category filters apply to both suggestions and the final catalogue selector. Click or ArrowDown/Enter selects the exact catalogue ID, Escape dismisses, and zero matches disables item submission. Suggestions use native buttons, not a password or command editor.
- The owner explicitly requested removal of repeated administrator password verification. Tournament admin operations now rely on the existing authenticated stable-owner session, CSRF, confirmation and revision/idempotency checks. The secondary password modal/token/endpoint are removed; the old additive table is preserved for compatibility and expired rows are still pruned. No other account/password or financial protection is changed. This supersedes earlier ten-minute reauthentication notes below.
- The local-only fixture uses two genuine Mojang texture assets as illustrative heads; they are not claimed to be the named demo entrants' actual skins. Production still uses Paper-provided actual textures and never a nickname-based third-party fallback. No fixture data is deployed.
- Validation: 127 website tests, TypeScript and 10 targeted tournament tests pass. The first parallel complete Worker run hit three 5-second timeouts and a disposed-runtime warning; the unchanged suite passes all 94 tests when rerun sequentially with explicit 20-second test/hook limits (no repository timeout change). Chrome confirmed visible suggestions, keyboard selection of exact ID, no-match blocking, zero password inputs and 20 loaded demo head canvases. Production version `c8d8c961-b9eb-4f19-b9d2-ec89a2069e6d` serves matching assets; anonymous API remains 401, unsigned bridge 403. No real tournament/admin reward mutation, database migration or Minecraft restart was performed.

## Compact tournament workspace (2026-10-20)

- Turnaj-admin is a settings-only workspace, not a duplicated player dashboard. Six compact category buttons switch Rules, Players, Matches, Rewards, Timing and Controls without discarding inputs. One roster has contextual actions per entrant; replacement choices exclude enrolled players. Match operations carry their concrete match ID and force-win offers only its opponents. Rewards are grouped by placement with inline removal and a collapsed add form. All mutations retain existing typed API, reauthentication, confirmation, revision and bridge checks; no backend/schema change.
- Both tournament routes sit immediately above Settings, with trophy/control icons. The public page keeps the bracket, personal state and rewards, with smaller spacing and collapsed history/activity. Actual skin rendering remains unchanged. Linked but offline users are not told to pair again. Live polls preserve form drafts and disclosure state; admin next-phase status refreshes independently. Native dialog motion uses existing easing tokens, 200ms opacity/scale transitions, keyboard immediacy and reduced-motion variants; recurring match updates never replay entrance motion.
- This is a web-only deployment: no Minecraft JAR, server restart, database migration or production tournament mutation is needed. Browser and automated validation evidence is recorded separately from live match verification.
- Validation: all 126 website tests and production dry-run pass. Chrome checks cover desktop and 390px mobile, one roster/one visible admin section, no duplicated bracket, preserved reward input after a synthetic revision change, six bracket connectors, native match dialog/Escape and CZ/EN. Fixture actions are read-only and never forwarded to production. Final Worker `e2692889-16f5-4c64-a2f1-ed30d4df2866` serves exact source-matching JS/CSS (HTTP 200); anonymous tournament access remains 401 and unsigned bridge 403. Actual production tournament actions were not exercised.

## EconomySuite tournament portal (2026-10-19)

- EconomySuite 2.46.0 adds authenticated `/economysuite/tournament` and owner-only `/economysuite/tournament-admin`, with matching route/login-return allowlists and a separate `tournament.js` asset. The existing light Pantheon shell, CZ/EN, responsive controls and reduced-motion behavior remain. Bracket avatars use the actual Paper profile texture (face plus hat layer), not a name-based avatar service; invalid/unavailable textures have an initials fallback.
- The signed outbound bridge carries a bounded tournament/catalog snapshot separately from normal player exports. Browser polling runs every two seconds while visible, preserving admin form values and requiring revision refresh for stale submissions. Online Minecraft authentication is mandatory for player signups; the web owner can manage offline in Minecraft. The owner email is bound once to stable customer ID, with session-bound ten-minute password reauthentication and explicit confirmations. No arbitrary commands, raw item metadata, Stripe changes or new network port are introduced.
- Apply only additive EconomySuite migration `0009_tournaments.sql` before the account Worker deployment. Tournament outbox/audit and history are separate from financial operations. Requests expire after 15 seconds, bind the current player link and plugin instance, and reject stale tournament revisions. Plugin receipts prevent replay; a crash after a processing claim requires manual inspection rather than a potentially duplicating blind retry. Normal financial bridge delivery remains independent of tournament endpoint failure.
- Tournament rewards share `/giveaway` catalog definitions and persistent mailbox delivery; generated catalog prizes never refund physical items to the admin. The first-login pairing GUI uses existing locked inventory/sounds/navigation and waits for fresh linking knowledge; automatic mailbox opening cannot replace another open menu. Existing periodic-quest work is preserved. Local tests and mocked Chrome desktop/mobile screenshots do not establish live Paper, authenticated production mutation or production JAR installation; report those separately.
- Release evidence: 121 website tests, the full 92-test backend suite and final 9 targeted tournament tests pass. Owner-approved private ignored D1 backup and sole migration 0009 preserved counts 21/19/97/9 and clean foreign keys. Final production Worker/assets version `ba85fbf7-eecd-4e24-aa85-d85bf29c5933`; source-hash/HTTP asset checks and anonymous/unsigned security checks pass. No production Minecraft JAR replacement, server restart, authenticated owner mutation or live tournament/30-player test was performed. The plugin has 65 focused and 596 broad passing tests, with two pre-existing live-registry Orders cases explicitly excluded only from the local broad run.

## EconomySuite unified periodic quests (2026-10-19)

- EconomySuite 2.45.0 removes the legacy random 30-minute task batches and exports only the existing `progression.yml` daily/weekly quests. The bridge payload uses `progress.tasks_version: 2`, separate `daily`/`weekly` arrays, cycle IDs, progress, completion, coin rewards and points. Plugin task IDs, reset semantics and existing progress/earnings remain unchanged.
- Overview and Progress share the same period renderer. API sanitization drops old `progress.tasks` at ingest and read, including previously stored snapshots, so an older plugin shows a truthful waiting-for-sync state rather than retired tasks. Rewards remain in-game only; no new web claim, database migration, payment, secret or account change is introduced. The obsolete +20 task-XP row is removed; current daily/weekly XP sources remain.
- Source tests cover safe/limited payloads, old stored snapshots, signed sync-to-account round trips, CZ/EN rendering, escaping and separate cycles. Production deployment and live plugin synchronization must be reported separately from local validation; the website needs the new JAR's next signed snapshot to display quests.
- Validation: all 115 website tests and 84 Worker tests pass, along with TypeScript, JS syntax and production dry run. Account Worker/frontend version `e5d986c0-8893-4e08-bf69-f1101420a988` is deployed; cache-busted JS returns 200 with an exact source match, anonymous account access stays 401 and unsigned bridge sync stays 403. No authenticated live quest data or Paper restart was tested; install the new plugin to supply version-2 quest snapshots. No public-site deployment is required because the account Worker bundles its frontend assets.

## EconomySuite rank presentation (2026-10-18)

- At the operator's follow-up request, Store contains currency packages and its daily reward, without rank cards, active-rank panel or comparison. Rank cards on the dedicated public `/economysuite/rank` navigation entry open a native modal with all inherited benefits. VIP uses a yellow crown, VIP+ a green shield, MVP a light-blue gem; existing portal typography and shell remain. The Rank page also hosts the coloured semantic comparison.
- Benefit rows are shared between details and comparison; prices and buy eligibility come from the existing live catalog. Preview performs no mutation. Ordering closes the detail dialog and opens the unchanged consent/payment flow; unlinked visitors get sign-in/pairing actions. No Stripe catalog, secret, entitlement or database changes are needed.
- CZ/EN copy, keyboard-native Escape/focus behavior, scrollable mobile table and narrow-screen dialog are covered by website tests; cache-busted app assets and the Worker route/login-return allowlists must ship together. This web-only update needs no Minecraft JAR or server restart.

## EconomySuite production rank launch (2026-10-18)

- The operator explicitly waived Stripe sandbox payment/refund tests and authorized backing up/replacing the old Exaroton JAR and starting the offline server. This supersedes the earlier sandbox-access blocker below. No real or sandbox payment/refund was executed.
- Backed up production EconomySuite D1 outside Git; applied only its 0007/0008 migrations. Orders/consents/bridge operations/player links stayed 21/19/87/8; foreign-key check clean. Installed EconomySuite 2.41.2 after backing up the old JAR and complete data folder. Actual Paper startup and signed polling confirm ranks_version=1 and web_daily_version=1.
- Published live one-time VIP/VIP+/MVP at 39/69/99 CZK for 604800 seconds. Only production has ECONOMYSUITE_RANKS_ENABLED=true. Final Worker/assets version e7b6781d-8c96-459f-b3bd-358237ff344b; current catalog and anonymous/unsigned authentication checks passed. Existing currency products, webhook secret and LongJumpReplay license DB were unchanged.
- Production rank utility allowlist uses existing WorldGuard spawn/spawn and lobby/lobby regions, not whole worlds. Client visuals, actual payment delivery/refund and 30-player tests remain unverified. ProtocolLib toast incompatibility is a separate existing runtime warning, not a rank-delivery failure. Exact product/price IDs, backups and recovery are in docs/ECONOMYSUITE_RANKS_PRODUCTION_2026-10-18.md.

## EconomySuite rank completion pass (2026-10-18)

- EconomySuite 2.41.2 fixes staff-only descriptor gates on rank `/craft` and own `/ec`, independent glow/container cleanup, immediate expiry checks, master-switch consistency and backwards-compatible appearance preset switches. Payment revision identity is checked on replay; rank delivery rejects unsafe timestamps/revisions.
- The account portal labels expired rank snapshots as awaiting sync instead of presenting an active rank/frame. Keep existing portal design and CZ/EN text; never compute a new entitlement from a stale browser snapshot.
- Actual staging work: isolated EconomySuite D1 migrated through 0008; foreign-key check clean; staging Worker deployed as `63274c7b-cbe5-45d0-a13d-1b23d55f229d`. Anonymous account=401 and unsigned bridge=403. Purchase flags remain off. This is not a production deployment or real payment validation.
- Stripe was reconnected but exposes only the live Tomas Pisar account, no sandbox. A read-only Pantheon catalog audit found currency products but no ranks. The operator was asked to add sandbox access; no product/payment writes occurred. Production read-only checks show 0007/0008 pending. Do not enable rank sales, claim sandbox payment success or install/restart the production plugin until the remaining checklist is performed. See `docs/ECONOMYSUITE_RANKS_COMPLETION_2.41.2.md` for exact status and continuation.

## EconomySuite daily website reward (2026-10-17)

- EconomySuite 2.41.1 adds a free 1–5-token claim in the account overview and store. It is separate from Minecraft `/daily`, requires a verified linked player and authenticated/CSRF-protected POST, and needs neither a purchase nor a rank. Normal gameplay token eligibility remains authoritative; earned tokens wait in the existing pending wallet when necessary.
- Apply `licensing-api/economysuite-migrations/0008_web_daily_rewards.sql` after previous migrations. A unique Minecraft UUID/Prague calendar-day claim and transactional outbox preserve the first random amount under concurrent requests, retries and account relinking. Reset is midnight Europe/Prague, including DST, not a rolling 24-hour cooldown.
- New `web_daily` operations use the existing signed outbound bridge and are only polled by `web_daily_version: 1` plugins. Offline/older servers leave them queued. SQLite credit, token ledger, per-day evidence and operation acknowledgment share a transaction. No Stripe products, rank-time rules, active-play counters or in-game calendar grants are changed.
- The website polls delivery status without replacing other forms. The existing 10-line game checklist merges `Hra` and `Web` onto one short daily row with independent click actions. The same combined state feeds the rotating bossbar and disappears only once both are claimed. Unavailable/stale remote data remains unknown, not falsely complete.
- Validation and activation instructions are in `docs/ECONOMYSUITE_WEB_DAILY_2.41.1.md`. Local checks are not a Paper/client test or production deployment. Existing rank sales remain opt-in and were not enabled by this update.

## EconomySuite weekly supporter ranks (2026-10-17)

- EconomySuite 2.41.0 adds VIP/VIP+/MVP as distinct seven-day rank products, with 39/69/99 Kč one-time prices. The existing account store and payment bridge are reused; LongJumpReplay licensing and currency fulfillment are unchanged. Time starts at the verified payment timestamp, including offline time; higher ranks pause lower-tier remaining time.
- `licensing-api/economysuite-migrations/0007_supporter_ranks.sql` preserves existing orders and consent references while extending product kinds. Rank revisions carry time instead of coins/tokens. Signed polling gates delivery on `ranks_version: 1`; the separate optional `ECONOMYSUITE_RANKS_ENABLED` flag defaults off, and rank checkout also requires a compatible reported plugin.
- The portal removes retired cosmetic titles, supports prefix/color/aura/hat selections, displays synchronized rank state and frames, and explains offline expiry and shared boosters. Existing identity, navigation, reduced motion and hosted Stripe consent flow remain intact. The bounded block-model pets, emotes, timed access and shared bonus calculations live in the plugin, not a second web entitlement system.
- Validation: 74 Worker tests passed, including rank fulfillment/refunds and a populated D1 migration rehearsal. Website checks cover current appearance submission and rank copy; final counts and plugin validation are recorded with the release. A connected Stripe tool required reauthentication, so no actual sandbox purchase, live publication, production migration/deployment, Paper/client visual verification or server restart was performed. See `docs/ECONOMYSUITE_RANKS_2.41.0.md` for the activation checklist. Do not enable sales merely because the local tests pass.

## Pantheon registration and pairing clarity (2026-10-15)

- The temporary owner testing link was withdrawn on request on 2026-10-15: removed its sole static redirect rule. Cleanup is scoped to the two owner-confirmed disposable website accounts and temporary preview artifacts, preserving other accounts, financial records, in-game progress, balances and operational logs. Account-cleanup SQL was rehearsed with foreign keys enabled and refuses accounts with purchases or game rounds.
- EconomySuite registration uses the existing centered login card, logo and working CZ/EN control without the public header, hero or product selector. The shared account script scopes this presentation to player registration; LongJumpReplay registration and authentication stay unchanged.
- Pairing presents three numbered steps, marks the current step with `aria-current="step"` and a green next-step label, and highlights the matching action card. Completion removes the next-step highlight. Existing fragment/session pairing tokens and account authorization remain unchanged.
- A valid incoming or unexpired session pairing token also shows the same three-step guide beside registration/sign-in. The auth card stays centered independently; the guide moves below it on narrower screens. Its translated text participates in the existing CZ/EN switch.
- The current step has a clearly visible green outline, halo and tint pulsing over 1.6 seconds in the auth guide and portal. Only a decorative pseudo-element's opacity animates; content stays still, completed steps do not pulse, and reduced-motion uses a static glow.
- Regression tests execute the compact registration and pairing guide in both languages. Local browser fixtures verify registration and the player-approval/command stages without creating accounts or binding real players.

## RelayLab domain migration (2026-10-14)

- RelayLab's canonical URL is `https://relaylab.tomaspisar.cz/`. The public `longjumpreplay` Worker serves its existing HTML at the new host root, with shared assets and same-origin swimming API routes. Public navigation points back to tomaspisar.cz.
- `/products/relaylab`, `/software/relaylab` and `/swimming/relaylab` permanently redirect to the new domain, preserving suffixes and queries. Catalog links, site config, canonical/Open Graph URL and sitemaps use the new origin.
- Wrangler declares all three public Worker custom domains and runs the Worker before assets so root rewriting and old-page redirects cannot be bypassed by static HTML. RelayLab has its own robots/sitemap; other public page paths on its host redirect to the main site.

- Validation: all 97 website tests, JavaScript syntax, deployment dry run and diff checks pass; application self-test passes. Public Worker version `b9f3e0ba-06d2-4d25-a0e6-449d775e9301` is live. HTTPS app/assets/API return 200, all three legacy RelayLab entry points return 301, and browser search shows real swimmer suggestions on the new hostname.

## Shared account text encoding repair (2026-10-14)

- Corrected mis-encoded UTF-8 strings in `website/tomaspisar.cz/assets/js/account/account.js`, including the Czech login button, OTP/reset buttons, registration labels and login status messages. The shared script serves both LongJumpReplay and Pantheon accounts; authentication and API behavior are unchanged.
- Dynamic login/registration button labels update both language data attributes, preventing a language switch from restoring stale text for a different form step.
- Follow-up audit corrected missing Czech diacritics in the effective password-rule messages, name validation and account setup button. "Přihlašuji…" and related login/reset/registration strings are checked for encoding regressions; no credentials or account data are needed for these checks.
- Regression tests reject mojibake and execute the login mode handler to check the Czech labels for password, OTP and reset flows. Production verification must check the served JavaScript and rendered Czech button, not just the static HTML label.
- After explicit owner approval, deployed the shared frontend asset to public Worker version `f88be335-09aa-4773-be80-5edae8226f3e`. All 93 website tests, syntax/diff checks and deployment dry run pass. The exact shared asset URL used by both portals returns HTTP 200, matches the local source and has no detected mojibake. Browser checks confirm the Czech login button on both portals; the pending "Přihlašuji…" message is tested with a local mocked API, not a real authenticated login.

## PANTHEON restrained motion (2026-10-14)

- EconomySuite extends its existing motion tokens in `app.css`: reversible native navigation drawer transitions, pointer press feedback, immediate keyboard actions and reduced-motion fallbacks. Dashboard panels and pairing steps no longer replay entrance animations when data or filters re-render. Loading placeholders use opacity rather than animated background painting. Styles stay in the existing served asset allowlist; no Worker routing changes are needed.
- No API, authentication, payment, plugin, or LongJumpReplay dashboard behavior is changed. All 89 website tests pass and the production dry run passed. Deployment `9615d160-bcfc-40b1-ad85-3d4951f269bf` is live. Chrome checks at 390px confirmed served motion styles, 220/180ms pointer drawer transitions, zero-duration keyboard dismissal and stationary dashboard panels. Reduced-motion is tested structurally; real-device/frame-time profiling was not performed.

## PANTHEON domain migration (2026-10-13)

- EconomySuite's canonical account origin is now `https://account.pantheon.tomaspisar.cz`; LongJumpReplay stays at `ljr.tomaspisar.cz`. The existing separate D1 database and host-only account cookies are preserved; users sign in again on the new hostname.
- Old `minecraft.tomaspisar.cz` web paths redirect with 308 while retaining paths and queries. API requests are not redirected, preserving signed bridge and Stripe webhook compatibility. New host detection, frontend links, email branding and production-game origin checks use the canonical origin.
- Minecraft DNS uses DNS-only aliases to Exaroton's dynamic address and SRV owner after the owner confirmed the temporary test address works. Map delegation belongs only to `map.pantheon.tomaspisar.cz`, leaving the parent available for the account Worker and GitBook wiki.
- No account/database migration, payment catalog change or desktop application change is included. All 61 Worker tests (30-second test bound), 86 website tests, TypeScript, deployment dry runs and git diff checks pass. API deployment `70ce6b3e-98c4-41a7-8af5-d4bdf8dbc5a7` and public asset deployment `616c8b9b-dda5-47fd-ada5-6f26dda2777f` are live. The new portal has a valid HTTPS certificate and renders the correct Pantheon login; the new map renders all six world links over HTTPS. Authenticated live login/purchases were not performed. GitBook domain setup is blocked by its ended trial pending owner approval for a plan decision.

## Public legal pages layout repair (2026-10-11)

- All 16 `/legal/` pages now load the public homepage's `pages/legacy.css` foundation before `components.css`. Its missing reset, flex navigation and automatic section margins caused the broken, left-aligned layout. New `pages/legal.css` is scoped to legal pages and follows the existing cream, teal, amber, condensed-heading and rounded-surface design.
- Every legal document uses the public header and a reachable mobile menu. Five LongJumpReplay documents were missing the header, footer and shared script entirely; purchase terms were missing the script. These now use the existing public-site shell. Documents have a centered 900px reading surface, back links, safe long-text wrapping and native collapsible contents with heading anchors where there are at least four sections.
- The bilingual legal directory groups all 15 documents into website/privacy, LongJumpReplay and EconomySuite. The previously omitted LongJumpReplay refund document is linked. Document wording, policy versions and legal/business placeholders are preserved; this visual repair does not resolve the outstanding legal facts or change any account, payment, licensing or plugin behavior.
- Validation: 86 website tests pass, including regression coverage for legal stylesheet order, published assets, complete directory links, mobile-menu availability and contents anchors. Browser checks across all 16 routes at desktop and 390px found centered layouts with no content overflow; 320px directory, menu interaction and keyboard contents expansion were also checked. Public Worker deployment dry run and `git diff --check` pass.
- Public Worker deployment `e90de8aa-0929-402b-8077-fdedea006c82` is live. All 16 production legal routes return HTTP 200 with the new stylesheet; browser checks confirm centered production pages and the 390px EULA layout. Account/licensing Worker and plugin were not deployed.

## EconomySuite appearance submission fix (2026-10-11)

- The combined appearance form snapshots prefix, color and title selections before awaiting any request. Native events clear currentTarget after dispatch; reading it after the first cosmetic request caused the remaining requests to crash on Safari and other browsers. Snapshotting also preserves the submitted choices if polling replaces the form or a selection changes in flight.
- Duplicate submissions are ignored while the button is busy. The existing server-authoritative cosmetic endpoints and queued confirmation copy remain unchanged; failures restore the button and do not announce a fully queued appearance. Regression tests simulate currentTarget becoming null and an API failure. The script cache key is bumped for deployment.
- Validation: 83 website tests pass. Production deployment 44e74502-ac5e-4d3c-935a-9dfdb8d76723 serves the corrected JavaScript with HTTP 200, and the authenticated appearance form renders existing selections. Live submission was not performed: automation approval rejected production cosmetic mutations without explicit test authorization. Plugin-applied results are therefore not claimed as verified.

## EconomySuite compact sticky header (2026-10-11)

- The EconomySuite header stays at the top while scrolling, with a 64px desktop / 60px mobile single-row layout and tighter Pantheon / EconomySuite • Novaryn Solutions branding. The account icon links to the existing account settings route; sign-out remains in the header.
- LongJumpReplay switching and the bilingual language control now live at the bottom of the shared sidebar/mobile drawer. They use the same DOM nodes when navigation moves across the 650px breakpoint, preserving handlers and language persistence. The 320px layout keeps touch targets without a second header row. No authentication, payment, plugin or LongJumpReplay dashboard behavior changes.
- Validation: all 81 website tests pass; browser checks at desktop, 390px and 320px confirmed the layout, drawer controls and sticky header after scrolling. Production account Worker deployment e881467f-a1f6-4b27-8fd6-555bb61833ac serves the cache-bumped assets; the authenticated live store confirms the account link and relocated controls. No public-site Worker deployment was needed.

## EconomySuite mobile navigation and toast feedback (2026-10-11)

- The EconomySuite portal uses a header menu button and native modal navigation drawer at widths up to 650px. The same sidebar and links move back into the desktop layout above that breakpoint; the drawer supports keyboard focus, Escape, backdrop dismissal, and Czech/English labels. Product switching and sign-out remain visible in the header.
- The clickable server-status pill retains its colored status dot and connecting pulse, with no separate refresh/loading circle. EconomySuite action notifications use the existing shared toast API; structural dashboard states, purchase agreements, and destructive-action confirmations remain in their relevant views.
- Refresh uses one promise toast until the matching refresh operation is acknowledged by the plugin and dashboard data reloads. Unrelated snapshots do not count as successful refreshes; failures/timeouts restore the control for retry. Portal asset cache versions are bumped, with no licensing, payment, database, plugin, or LongJumpReplay dashboard changes.
- Live browser checking revealed that the shared promise helper drops the visible class when updating a toast. EconomySuite-only CSS keeps active toasts visible after updates while preserving their dismissal transition; the shared LongJumpReplay feedback implementation is unchanged.

## EconomySuite `/web link` registration flow (2026-10-08)

- `/web link` in EconomySuite 2.29.2 sends numbered Czech/English chat steps with clickable aqua bold buttons for the Minecraft formatting guide and direct player-account registration. Pairing URLs and tokens are never displayed in chat. The registration URL includes the short-lived pair token in its fragment; `assets/js/account/account.js` stores it in sessionStorage on the Minecraft registration route so it survives account creation and sign-in before `/economysuite/pair` resumes. Existing players can use the login switcher.

## EconomySuite leaderboard defaults (2026-10-08)

- Migration 0006_leaderboard_default_on.sql changes new player_links.leaderboard to default 1 and enables existing linked players except the protected xpisar10@gmail.com record, which is preserved exactly. The authenticated privacy endpoint still permits explicit opt-out. Rankings return only Minecraft UUID/name and an allowlisted selected statistic; missing snapshots count as zero. Settings copy explains the default in Czech and English; emails, balances and purchases are not exposed.

- Verified: 59 Worker tests, 75 website tests, TypeScript and git diff checks passed. Production migration rehearsed from a private D1 backup and verified after application (4 linked / 4 visible; protected customer/link unchanged). Deployed API 43b7f1fb-abba-4a1e-88c6-1d84f074d99a and website 23446f3a-21dd-4b68-b4c5-e808ca296f56. Live assets return 200 with the updated default-on copy; anonymous rankings remain 401.

## Separate product account domains (2026-10-08)

- Login keeps the compact card and canonical product switcher; Forgot password, email-code login and registration are collapsed under Show other options. No destination label or explanatory copy is shown.

- LongJumpReplay uses `https://ljr.tomaspisar.cz/login`, `/register` and `/dashboard/*`. EconomySuite uses `https://minecraft.tomaspisar.cz/login`, `/register` and `/economysuite/*`. Authentication requests are same-origin. Public links, desktop activation defaults and plugin portal/store defaults use the product domain.
- `licensing-api/src/portal-domains.ts` scopes authentication from the request host/trusted API origin, never body/query product selectors. Minecraft auth tables live in EconomySuite D1 (`0004_separate_accounts.sql`); LJR auth remains in licensing D1. Sessions and CSRF use distinct `__Host-` cookies without a Domain attribute. Minecraft registration creates no LJR customer; password resets/changes/logout remain product-specific. Minecraft cannot call licence/billing APIs; LJR cannot call EconomySuite APIs.
- Account-domain pages are retired with product-specific redirects; old account authentication APIs return 410. Only signed bridge/payment webhook compatibility remains so an installed plugin or existing Stripe endpoint continues functioning. New callers use minecraft.tomaspisar.cz. No legacy shared cookies are accepted. Game production activation is now supported explicitly; see the public launch entry below.
- Migration preserves Minecraft customer IDs, password hashes, original timestamps and player/order data. The two non-protected Minecraft-linked accounts are removed from LJR only after verified copies. `xpisar10@gmail.com` is excluded from every source update/delete. Private snapshots/SQL plans belong in ignored `licensing-api/outputs/domain-split/`; safeguards and runbook are in `docs/PORTAL_DOMAIN_SPLIT.md`.


## EconomySuite public games deployment (2026-10-08)

- The owner explicitly confirmed the launch review complete and authorized public deployment. Production Worker activation requires ECONOMYSUITE_GAMES_ENABLED=true and the scoped minecraft.tomaspisar.cz origin. LJR and retired account origins remain excluded.
- New bridge migration 0005_games_activation.sql adds games_enabled with a default of zero. Signed polls must explicitly report games_enabled=true as well as es-games-1 before any new bet is accepted. Older plugins and disabled servers remain unable to accept new bets. Supported plugins still receive pending operations while disabled so stored results can be recovered.
- EconomySuite 2.29.1 adds website.games-enabled (default false). Production activation requires website.environment=production and the canonical Minecraft portal origin. The existing test flag remains isolated to test origins. The owner will install the provided JAR and enable the server setting; no server installation/restart or Paper runtime validation is claimed by this web deployment.
- Player-facing disabled messages now describe the actual website/server state. Existing betting animations and recovery stay unchanged. Launch documentation is docs/ECONOMYSUITE_GAMES_LAUNCH.md.

## EconomySuite initial isolated portal games release (2026-10-08)

- EconomySuite-only `/economysuite/games` adds coin toss, dice (10/25/50 percent) and a six-sector wheel with exactly 95 percent expected return. Payout multipliers include the original stake. Coins/tokens remain separate; pending tokens are excluded by the authoritative plugin.
- `licensing-api/src/economysuite-games.ts`, EconomySuite D1 migration `0003_games.sql`, and `website/tomaspisar.cz/account/economysuite/games.js` implement session-owned rounds, CSRF/rate limiting, atomic queuing, database concurrency/cooldown guards, structured signed acknowledgment validation, history and exports. The plugin in `C:\Users\xpisa\PROJECTS\EconomySuite` settles with SecureRandom inside the shared SQLite gameplay transaction and persists results before acknowledgments.
- At the initial isolated release, feature flags defaulted to false in every checked-in Worker environment. The initial production guard rejected new bets even if the flag was enabled; test activation still requires a non-production portal. The plugin defaults to disabled; its test mode requires website.environment=test, website.games-test-enabled=true and a non-production HTTPS origin. That initial test scope has been superseded by the explicitly authorized public launch above. Existing Stripe prices/products/checkout and the LongJumpReplay product are unchanged.
- Expired requests remain pending on D1 until a capable plugin explicitly rejects or replays the committed result. Never release a pending round solely on timeout: a payout may already have committed. Browser recovery reuses the original key. Manual account erasure must resolve pending work and include both D1/bridge and plugin history under the existing reviewed privacy-request workflow; see EconomySuite `GAMES_TESTING.md`.
- Betting animates a neutral coin flip, dice tumble or wheel rotation while waiting; only plugin-confirmed outcomes are revealed. Reduced motion replaces spatial movement with a gentle opacity pulse. Confirmed results do not replay on routine polling.
- `website/scripts/preview-economysuite-games.cjs` provides synthetic loopback UI data only. Real Paper bridge acceptance is a separate validation step; the owner later confirmed the launch review complete and explicitly authorized production as recorded above.


## Session retention and editable athlete order (2026-09-15)

- `src/session_storage.py::SessionStore` creates an operator-facing session directory under `Desktop/LongJumpReplay Sessions/<session>_<timestamp>/` with a crash-safe `session.json` manifest and separate recordings, exports, evidence, frames, thumbnails, diagnostics, and `.incomplete` folders. The manifest is written through a temporary file and atomic replace.
- Closing the application now asks which session categories to keep. The live RAM buffer is never treated as durable storage. Unselected session categories are moved to the recoverable `.LongJumpReplay-Trash` folder instead of being permanently deleted; empty category folders are ignored.
- Existing configured cache/recording/export roots remain unchanged for backwards compatibility. The new session manifest records the existing attempt media paths, so legacy recordings and recovery remain visible to the current browser while the session folder provides a durable session index.
- The competition strip and File menu contain `Edit athlete order…`, opening `src/roster_editor.py`. Operators can add, remove, and move athletes before attempts exist for the active group. The editor renumbers `competitor_number` and `start_order`, persists through `AdjudicationSessionStore.replace_group_roster`, updates competition counts, and refreshes the existing board/selectors. Once a group has adjudication records, its roster is intentionally locked to protect recorded results.
- The editor uses the existing native Tk theme and popup centering utility. Existing CSV/XLSX/JSON roster import remains the bulk-import path; the editor is the quick manual correction path.
## Automatic take-off advisory (updated 2026-12-03)

- The capture source offers frames to the latest-sample gate independently of Tk preview refresh. When Auto is armed, capture retains the original recording frames at least 30 times per second where the source allows it. Slow files use their native frame rate. The saved retention setting and JPEG quality are preserved.
- Calibrated shoe tracking uses the pre-event board as a median background. It filters shadows and strip-shaped changes, then checks a compact shoe in adjacent frames against the saved legal and foul sides. The same decisive frame is used in replay and the advisory. A missing shoe is Review. Saved line-only calibrations keep their temporal projection path.
- The startup calibration previews the legal and foul sides and saves the operator's orientation with the camera geometry. The wizard can trace the white board and adjacent dark band when they extend to an image edge. With reliable edge evidence, shoe classification and the preview use the local curvature between the confirmed handles.
- Auto Detect keeps recording while opening each detected attempt for frozen review. Optional automatic verdicts save clear Valid and Foul results against the exact attempt and evidence frame. The referee controls the return to Live. The same replay cursor drives the main view, timeline and Projection while frozen. Live frame steps are scoped to a visible retained projection. The viewport holds the last projection while a new frame renders, with fixed space for caption and progress. Source frame times stay available while the encoded attempt remains in memory. See [the current replay workflow](docs/codex/JUDGE_REPLAY_CONTROLS_2026-12-05.md).
- The validation runner accepts an optional foul polygon in schema 2. Reports and athlete footage stay outside Git. The supplied 25 FPS AVI has decode gaps, one camera angle and only three independently visible fouls. The release gate still requires representative camera, lighting, footwear, timing and visibility strata. See `docs/codex/AUTO_DETECT_2026-12-03.md`.

## Top-down evidence and manual Freeze (2026-12-03)

- Board rectification is independent of the visible white board crop. The review viewport includes the adjacent approach and foul-strip pixels, and its overlays use the same transform as the raster. Clipped calibration supports visual review; centimetre measurement requires a full board.
- A projection preview works with a session-local calibration. Operator edits retain the existing explicit save path. Automatic verdict display is tied to the stored decisive frame.
- Manual Freeze can reopen a recent automatic pin for the current athlete. An advisory arriving after the operator returns to Live is persisted without changing playback. Real-video and synthetic checks are in `docs/codex/PROJECTION_FREEZE_2026-12-03.md`.

## Judge controls and Projection tab (2026-12-04)

- The Projection tab follows the latest capture and its decisive frame. Only the selected tab requests rectification. A single worker handles the latest requested preview, reports frame, calibration and render progress, and discards stale results on the Tk thread.
- Manual verdicts persist the attempt, frame index and source timestamp and return to Live immediately. Optional distance and wind stay available in Live. Deferred Review recordings are retained past normal TTL and cache limits and reopen on their recorded review frame.
- Take-off settings choose Off, Manual Freeze frame seeking or Auto Detect. Auto Detect continues during replay, opens the newest replay and keeps older attempts in Recordings. Clear Valid while Live records an official result with the exact source frame and `auto_detect` verdict provenance. Possible fouls and uncertain attempts still require a judge. See `docs/codex/JUDGE_LIVE_2026-12-04.md` for current behavior and verification.

## EconomySuite player portal (2026-10-05)

- Shared account login selects Pantheon using `?product=economysuite`; its separate dashboard is `/economysuite/*`. Player registration requires email/password without a real-name profile; `/dashboard/*` retains LongJumpReplay setup and licensing behavior.
- EconomySuite routes are isolated in `licensing-api/src/economysuite.ts`, assets in `website/tomaspisar.cz/account/economysuite`, and `ECONOMYSUITE_DB` uses separate production/staging D1 databases. The Pantheon plugin uses an optional outbound signed bridge and two-step `/web link` / `/web confirm` pairing.
- Stripe catalog metadata governs coin/token packages, and a separate signed webhook handles currency deliveries, refunds and disputes. The LJR checkout handler explicitly ignores EconomySuite sessions. Live purchases were enabled on 2026-10-06 after the catalog, staging rehearsal, and hosted Paper startup/shutdown checks passed.
- See `docs/ECONOMYSUITE_PORTAL.md` for exact database IDs, secrets, live package prices, deployment, sandbox rehearsal and operator requirements. Automated tests, a real staging sandbox payment/refund rehearsal, and hosted Paper 1.21.11 runtime validation pass; real-player pairing and authenticated mobile checks remain operational smoke tests.

## Website organization (2026-09-13)

- The authoritative public website source is `website/tomaspisar.cz`. Public pages remain at the root; product pages now live under `products/long-jump-replay/` and `products/relaylab/`.
- General legal content is under `legal/privacy/`. LongJumpReplay-specific privacy content remains under its product directory because it covers the desktop application's licensing and activation flow.
- Shared public assets are centralized under `assets/`: CSS is split into tokens/global/components plus page styles, JavaScript is split into shared components/account/page modules, and product screenshots are under `assets/images/long-jump-replay/`.
- Account pages remain under `website/tomaspisar.cz/account/` because the separate `licensing-api` Worker serves that directory as its static asset root. They consume shared CSS and JavaScript from the public site's `assets/` URL.
- There is no fake static `api/` tree: public RelayLab adapter endpoints are handled by `website/main-site-worker.ts`, while authentication, licensing, Stripe and protected downloads remain in `licensing-api/src/`.
- Old `/software/...` and `/privacy` URLs are permanent redirects in `website/main-site-worker.ts`; the old full-width product row was replaced by a compact contextual strip. `/welcome/` remains because it has unique post-purchase/download guidance.
- The shared site shell now uses a shorter page-hero rhythm and a more balanced product hero; the homepage keeps its three-product chooser without repeating a second catalog callout.
- The global website header no longer exposes a redundant Downloads link; download actions remain in product and account content. LongJumpReplay product pages use a compact rounded context strip with Overview, Licensing, and Privacy links. RelayLab does not show a one-item local menu.
- `website/design-system/` is source documentation only and stays outside the public output. `website/wrangler.jsonc` owns the public site Worker; `licensing-api/wrangler.jsonc` owns the account Worker boundary.

## Portal registration and migration (2026-09-13)

- Customer registration is served at `account.tomaspisar.cz/register`. It verifies email ownership with a separate, HMAC-protected, expiring and attempt-limited challenge before collecting first name, surname, optional club name, and a 12-character minimum password containing a letter, number, and symbol.
- The authenticated dashboard includes `/dashboard/profile`, backed by the existing CSRF-protected profile and password endpoints. It edits first name, surname, optional club, and password; the verified account email remains read-only. The login screen keeps password sign-in primary, places recovery next, and hides OTP and registration under `Show other options`; mode-specific back controls must remain hidden on the normal sign-in view.
- The desktop activation dialog is choice-first: customer-portal QR pairing is the prominent recommended action, email verification and reusable-key activation are grouped as secondary alternatives, and the limited 72-hour evaluation has its own quiet section. Keep all activation callbacks and keyboard behavior connected when changing this composition.
- Portal OTP login no longer creates customer rows for unknown email addresses. Existing email-only customer rows are still supported, but their first verified portal access is routed through the registration completion gate before dashboard access.
- Migration `licensing-api/migrations/0011_portal_registration.sql` adds `portal_profiles` and `portal_registration_challenges`. Passwords remain in `customer_password_credentials`; OTP remains the recovery path. The setup token is stored only as a hash and is kept in browser memory, never in a URL or persistent storage.
- The account Worker serves the registration page from `website/tomaspisar.cz/account/register/`; shared CSS and `assets/js/account/account.js` handle the bilingual responsive flow. Dashboard data returns only setup-state metadata until the required profile/password is complete.

## Resize-only rendering bindings (2026-09-13)

- `src/theme.py::bind_resize_only()` centralizes the Tk `<Configure>` guard:
  callbacks run when a widget's width or height changes, but not when a
  toplevel is merely moved. This prevents expensive layout and raster redraws
  while dragging windows.
- The main window now suspends video/timeline rendering only during a real
  resize. Settings page canvases, responsive descriptions, Performance graphs,
  the timeline, video canvases, board calibration, and Top-down Projection use
  the same helper. Settings pages remain cached; navigation only shows or
  hides existing frames and never rebuilds them because of window movement.

## Screen-centred application popups (2026-09-12)

- `src/theme.py::configure_popup()` waits for the popup to be mapped, then measures the complete decorated Win32 window (including title bar and borders) and centres that outer rectangle on the full monitor containing its parent. This preserves the dialog's final requested size and works on secondary monitors.
- Packaged Tcl/Tk may return fullscreen as the string `"0"`; the shared helper parses that state explicitly instead of relying on Python string truthiness. Licensing and Top-down Projection windows that create `Toplevel` directly use the same utility. Deliberate full-screen review/projection surfaces are excluded.
- `src/theme.py` owns the desktop button system. New controls select a semantic variant through `button_style()` (`secondary`, `primary`, `success`, `danger`, `warning`, `neutral`, `toolbar`, `icon`, `destructive`, plus the four judge roles). Every role defines normal, hover, pressed, focus, selected, and disabled rendering in both themes; compatibility aliases keep older extensions and late-created dialogs consistent.

## Recording review integration and compact timeline (2026-09-12)

- The Recordings panel is a direct attempt-library view, without a separate search field. It shows a larger recording number and thumbnail, supports Open/Edit/Export/Delete plus the competition verdict actions, and uses the verdict colour for the active row.
- Double-clicking either a competition-board attempt or its recording opens the same attempt editor. The editor synchronizes replay first and edits verdict, distance and wind through the existing adjudication store; measurements remain available only in competition mode after a Valid verdict.
- Recording thumbnail preference is persisted in attempt metadata. Opening Top-down Projection commits the currently displayed frame; otherwise thumbnail generation falls back to the Take-off Assist candidate and then the frozen frame. Thumbnail extraction stays asynchronous and its cache key includes the selected frame.
- Event templates explicitly restore competition controls and board visibility after Judge-only replay. The notebook tab must be changed back to `normal` even when Tk still reports the hidden tab in `tabs()`.
- The timeline defaults to a compact 164-pixel target with a 150-pixel minimum, while the existing sash remains vertically resizable and stored non-legacy user heights remain respected.
- Camera startup feedback is source-aware: file input shows `Loading file source`, while camera input keeps the device-search wording.

## One-second review and live calibration snapshot (2026-09-09, 6.2.1)

- The logarithmic timeline detail range is exactly 1 to 3600 seconds and still
  defaults to 60 seconds. Existing saved values are clamped into that range.
- The board-calibration editor can replace its initial startup snapshot with
  the latest frame from the continuously running camera. Existing board and
  foul-area points are preserved in normalized image coordinates, including
  across a resolution change; the operator may adjust them or run detection
  again. A stale automatic-detection result from the replaced frame is ignored.
- The athlete timer preserves whole-second state thresholds but displays a
  tenth-second countdown (`MM:SS.t`) while running. A fresh application session resets the
  competition focus to the first enabled group, athlete 1, attempt 1.
- The competition wizard review page is static after rendering; readiness is
  refreshed only by the explicit Refresh action, avoiding repeated widget
  destruction and visible flashing.
- Main camera guide and board-outline visibility defaults are off while board
  detection remains enabled. The projection editor can still show outlines on
  demand.

## CPU-efficient review pipeline (2026-09-09, 6.2.1)

- The capture thread applies `store_every_nth_frame` before the encoder queue.
  Frames intentionally excluded from the rolling replay are still published as
  the latest live frame, but no longer allocate queue work or evict a frame
  that should be retained.
- Long Take-off Assist windows use a coarse reduced-ROI scan followed by an
  exact consecutive-frame refinement around the detected peak. Short windows
  retain the original full scan. Logs report window frames, frames actually
  decoded, stride, duration, candidate and confidence.
- `AttemptManager` keeps a bounded twelve-frame decoded LRU shared by replay
  stepping and projection loading. Cached packet frames retain their original
  timestamps; completed-video frames retain the derived media timestamp.
- Top-down reconstruction treats the selected measured outline as
  authoritative. Neighbouring observations first propagate it with sparse
  optical flow; full GrabCut shoe segmentation is limited to two failed-flow
  fallbacks. Diagnostics distinguish tracked observations and full refinements.
- Camera-profile undistortion maps are cached per resolution and calibration.
  The clean top-down board raster is rectified once, then copied for overlay
  rendering. Mouse inspection remains visualization-only.
- Temporary MP4 and manual export formats are unchanged. Direct MJPEG packet
  muxing is intentionally deferred until a bundled, validated muxer is
  available, because changing temporary media compatibility is higher risk
  than the processing optimizations above.

## Unified top-down review and calibration (2026-09-09, 6.2.1)

- The projection window keeps one operator-facing result. The original frame
  uses roughly 40% of visualization height and the larger Top-down projection
  uses roughly 60%; there is no second competing projection panel.
- Saved four-corner foul-area calibration is reused in the projection editor,
  with its two-point centreline derived only for measurement compatibility.
  Source overlays use consistent visible widths and remain independently
  hideable.
- Shoe detection searches beyond the physical board so a side-view heel and
  upper are not cropped away. The manual shoe editor adds an optional brush:
  paint once around the shoe and release to snap a resampled contour to nearby
  image edges without rerunning detection.
- Mouse zoom is a throttled local magnifier, normally 3x and adjustable from
  1.5x to 8x. It tracks the real image point under the cursor with light
  smoothing, ignores letterboxing, clamps edge crops, redraws overlays sharply,
  and never triggers analysis. Fullscreen retains cursor-anchored wheel zoom
  and adds drag pan plus double-click reset.
- Once automatic top-down compute completes, a separate fullscreen review
  compares the original frame with the computed top-down image and places the
  verdict outside both rasters. Any key closes that review; the normal
  single-result workspace remains underneath for editing.
- Verdict and confidence sit outside the raster as one LEGAL, FOUL, or
  UNCERTAIN badge. Observed geometry is solid green, estimated geometry dashed
  yellow, and the image contains no overlapping status text. The single
  modeless determinate bar is visible only while real compute stages advance;
  idle state is a compact completion line with measured duration.

## Compact desktop interface density (2026-09-07)

- The Tk interface applies a non-compounding `100 / 130` density ratio to the
  native Windows/Tk scale. Text and character-sized controls become about 23%
  smaller while retaining the computer's DPI factor. Shared button padding,
  inputs, tabs, table rows, and checkbox indicators are also
  tightened consistently; changing themes does not apply the ratio again.
- The public product page describes support for compatible high-frame-rate
  cameras, including qualified 120 FPS capture when the camera, driver, and
  computer support it, in both English and Czech.
- The product-page Requirements section publishes the practical bilingual event
  target from `docs/RECOMMENDED_SYSTEM_REQUIREMENTS.md`: Windows 11 x64, recent
  Core i5/Ryzen 5 or better, 16 GB RAM, an SSD with 10 GB free, Full HD display,
  and a USB 3 camera capable of 720p60 (with 120 FPS preferred for detailed
  review). It remains a recommendation, not a formally benchmarked minimum.

## Local top-view projection (2026-09-07)

- Frozen attempts can open a modeless Top-view projection window. It ranks
  seven nearby frames from retained packets or cached MP4, uses a local
  classical OpenCV motion/contour estimate with manual polygon correction,
  and projects the foot through a saved four-corner pad homography plus
  foul-line endpoints.
- Calibration is tied to the camera source, backend, device/file identity,
  and frame resolution; mismatches require recalibration. After the first
  camera frame on every launch, a skippable guided editor opens. A matching
  saved setup is presented for review and must be previewed and confirmed;
  otherwise the app detects the board and take-off line automatically. The
  operator can drag four thin board corners and four corners surrounding the
  take-off line, preview the clean result, and return to editing. No
  dimensions are entered; the PESMENPOL board dimensions 1201 × 340 mm supply
  a 120.1 × 34 cm top-view scale, while its 100 mm height is irrelevant to the
  planar homography. Older saved custom dimensions remain compatible.
- The view is decision support only. It never changes Valid/Foul or replaces
  the original camera evidence.
- Candidate ranking weights proximity to the Take-off Assist timestamp above
  raw motion, and compares chronological neighbouring frames rather than only
  consecutive frame indices. Foot extraction suppresses illumination-only
  darkening, searches an expanded calibrated-board zone, and scores compact,
  edge-rich contours so broad athlete shadows do not win by area.
- Take-off Assist uses the same colour-aware local-motion segmentation. Both
  newly cast shadows and regions where a shadow has just moved away are
  suppressed before temporal peak scoring, while dark shoes with hard edges
  remain eligible.
- Projection foot extraction derives its search bounds from the calibrated
  board rather than the narrower Take-off Assist ROI, uses clean frames from
  the attempt boundaries as background references, and weights proximity to
  the calibrated foul line. A real 1920 × 1080 cached attempt confirmed that
  the outline moved from a board speck to the shoe while Take-off Assist kept
  the correct event frame. Private recordings are never committed as fixtures.
- Measurement uses the detected or manually corrected sole/contact outline,
  never the shoe centre or decorative upper. The 120.1 cm physical axis is
  selected parallel to the calibrated foul line and the 34 cm axis is selected
  perpendicular to it, independent of camera rotation and corner-click order.
  The result is the minimum signed edge distance: positive clear, zero within
  uncertainty, and negative for the deepest crossing. Calibration, resolution,
  segmentation, and accepted-fit variation contribute to the displayed
  uncertainty. The board-centre side is inferred as legal and the persisted
  Flip legal side control corrects unusual installations.
- Candidate thumbnails are limited to the five most likely frames centred on
  the predicted frame, shown at about 160 × 100 with horizontal scrolling.
  Selecting one updates the planar board projection immediately and starts a
  cancellable local reconstruction worker. Switching frames or closing the
  window cancels and discards stale results; Tk widgets remain main-thread only.
- The optional Overhead shoe view fits a bounded parametric sole and explanatory
  upper using OpenCV/NumPy only, with a hard five-second deadline. Its single
  modeless determinate progress bar advances on real stages (preparing frames,
  isolating shoe, fitting model, rendering). Observed surfaces retain source
  colour, hidden surfaces use neutral shading, and the view is labelled
  Estimated shoe footprint. Low-confidence and timed-out fits are rejected while the
  corrected board projection remains available. Neither view decides Valid or
  Foul.
- The former bottom-right Board setup group is no longer shown. View → Board
  calibration reopens the same guided editor, while independent View toggles
  make the thin board and take-off-line overlays optional during competition.
- Advanced camera profiling is optional. A bundled print-at-100% 8 × 5-inner-
  corner checkerboard with 25 mm squares can produce a local lens profile from
  at least three sharp, distinct views; ordinary use still needs only the
  two-step board/foul-line calibration.

## Light-only website appearance (2026-09-06)

- The public website and account portal use one permanent light appearance.
  Theme controls, dark/system preference resolution, theme cookies, and dark
  palette branches were removed; old stored theme preferences are discarded.

## LongJumpReplay referee-first review (6.3.0)

- New installations use the independent replay workspace. Existing display and
  competition preferences migrate without replacing user recordings or camera
  settings. The View menu can open history and switch competition management.
- The playback controller owns the active pinned clip and frame. Automatic
  detection can produce retained, unassigned recordings and advisory results.
  Only an explicit operator action selects a review or records a verdict. A
  historical selection has no authority to advance the current competition.
- Capture-time guide, projection and source information is stored with each
  attempt. Exact displayed frame identity is checked before a video verdict.
  Evidence files are flushed and hashed before the verdict journal event;
  corrections preserve prior frame identity, evidence hashes and association.
- Competition association is an independent, explicitly confirmed update.
  Generic CSV/JSON exchange and the published split-name start-list XLSX are
  supported. AK2-specific result import into AK2 requires licensed validation.
- The optional 4K/120 check reports delivered resolution and capture/retention
  rates. Existing indexed packet retention and legacy readers are preserved.
  The prior physical 4K capture test demonstrated insufficient retention and
  a successful new hardware qualification is required for designated events.

## LongJumpReplay 4.0 recording and timeline release (2026-09-06)

- Version 4.0.0 adds explicit Record/Stop capture mode, ShuttleXpress capture
  controls, timeline zoom and millisecond wall-clock labels, a denser operator
  workspace, selectable video-file paths, and Windows friendly camera names.
- Applying Settings does not reposition an already-visible timeline sash. The
  release build generates a clean embedded default configuration and never
  packages the development computer's mutable root `config.json`.
- GUI release groups run in separate Python processes and receive one bounded
  fresh-process retry for transient Tk/synthetic startup races. A group that
  fails twice still stops the release.
- Release 4.0.0 was published on 2026-09-06. The 50,827,748-byte installer has
  SHA-256 `CCCCDCFAF65A52F7E6B6C310A93B54232920583324DB95DD42C398A5F390F3C3`.
  The release gate passed 157 non-GUI tests, 60 GUI tests in 17 fresh-process
  groups, source and frozen synthetic self-tests, installer construction, and
  public post-upload hash verification. The production licensing Worker
  deployment is `381c0b6e-3534-4866-819d-ae5b23ddaa40`; the main-site Worker
  deployment is `3e6ad8ea-3ae6-4cf0-9570-4dda40f6cbda`.

## Panel sizing, competition-board feedback, and update checking (2026-09-01)

- The Settings > Views page no longer exposes recordings-panel width or
  timeline-height inputs. Users resize both panes directly with their dividers;
  the measured sash positions remain persisted for compatibility and are still
  restored on startup.
- Competition-board instructions now wrap below the target controls as the
  window narrows. The board target formats the numeric athlete number before
  applying the `02d` translation placeholder.
- Manual update checks use a modal, single indeterminate horizontal progress
  bar until the real background check returns. Download progress remains a
  separate determinate bar with its existing cancellation behavior.

## Replay-only trial, contact form, and licence diagnostics (2026-09-01)

- The local 72-hour evaluation is now governed by a centralized capability
  policy: capture, freeze, replay, saved still frames, and three standalone
  video exports are allowed; competition setup, rosters, judging, verdicts,
  results, evidence, and competition packages are blocked. A live expiry poll
  locks the workspace and opens paid activation; the consumed marker remains
  non-resettable by the customer. See `docs/TRIAL_LICENSING.md`.
- The public Contact page uses a labelled form with name, email, topic, and
  message fields, including a dedicated club-licence / better-price topic.
  `licensing-api` sends validated submissions to
  `info@tomaspisar.cz` with the visitor as Reply-To, using origin checks,
  Turnstile, a honeypot, and D1 rate-limit metadata without storing messages.
  The public site key is configured in `website/tomaspisar.cz/site.config.js`
  and the private `CONTACT_TURNSTILE_SECRET` Worker secret is present in the
  production Worker configuration.
- Settings > Licence & account now shows version, licence state, signed
  authorization timing, device limit, last successful check, trial status,
  and a safe support-summary clipboard action. Authorization files remain
  backward-compatible when the new check timestamp is absent.
- Release 3.3.9 creates the desktop shortcut unconditionally by removing the
  optional `desktopicon` task. The installer is built and published through the
  standard release workflow after the source, GUI, frozen, and installer checks
  pass.
- The shared public and account-site header is fixed to the viewport while
  scrolling. The body reserves its desktop/mobile header space, and the mobile
  navigation remains positioned below the fixed header.
- Customer-facing support, product, licensing, privacy, and contact copy now
  uses a consistent Novaryn Solutions company voice in English and Czech. The
  About page presents the studio and its products as a company brand.

## Account portal readability redesign (2026-09-01)

- The account portal keeps its existing email-OTP recovery flow and now also
  supports optional password login, alongside the same dashboard routes,
  API behavior, themes, and bilingual content while presenting a quieter,
  more readable Evidence Desk layout.
- Repeated informational card groups were removed from Overview, Licence,
  Computers, and Billing. Secondary activation, billing, support, security,
  and sign-in guidance is retained behind native keyboard-accessible
  `<details>` disclosures.
- The account portal test suite asserts that the removed information-card
  pattern does not return; all website tests passed after the redesign.

## Stable customer downloads and immutable releases (2026-08-24)

- Website installer buttons always keep the configured
  `https://files.tomaspisar.cz/LJR_setup.exe` stable alias. The signed release
  manifest may update the displayed version, but it must not replace manual
  download links with the immutable versioned updater URL.
- `Publish-Release.ps1` checks the public customer-facing versioned installer
  before any upload. Matching bytes and their signed archived manifest may be
  reused; different bytes abort publication and require a version increase.
  All post-upload verification also uses the public URLs, so CDN-visible stale
  bytes cannot pass merely because the R2 control path contains newer bytes.
  Public verification requests use unique query strings so a pre-upload 404
  cannot mask a newly uploaded immutable object at the edge.
- Release 3.3.3 establishes a new immutable URL after two different 3.3.2
  installers had previously been published under the same versioned key.
- Release 3.3.4 was published on 2026-08-24 with installer SHA-256
  `88D2C8075D5E99FE5A75F3DF09EFB634A5E4F5B85480D0EEFACC10FA0F73F6B4`.
  The public signed stable manifest, immutable installer, and stable alias were
  downloaded and hash-verified after publication.
- Release 3.3.5 was published on 2026-08-24 with installer SHA-256
  `62C0C6E7F11641EB49C53CA70473374408BAB36D14FC7D9D2B62AC35292BF898`.
  It adds the Settings update-check action and preserves Settings modality for
  available-update dialogs.
- Release 3.3.6 was published on 2026-08-24 with installer SHA-256
  `9EEC47E69A8140C3B2BE07B17181FE484B9FFC20169E758C5759AF16A552C50D`.
  It also restores the Settings modal grab after current-version and update-error
  messages close.
- Release 3.3.7 was published on 2026-08-24 with installer SHA-256
  `B235564A8739D8430EA1FDCBA4608CB9ACC865508C5546CB9B5FD3F1D232B490`.
  It removes the unbounded pre-installer process wait.
- Release 3.3.8 was published on 2026-08-24 with installer SHA-256
  `AFDE4140A55A9F68100265F3D7B986603046DE04FF294F392713CEBABFBC6B16`.
  It is a metadata-only update-system test and the current stable channel
  release; it contains no application behaviour changes from 3.3.7.
- Release 3.3.9 was published on 2026-09-01 with installer SHA-256
  `2430865CA2D95315713DC86629DD334305C88672DB2AEA0AEC7C499F54DCF643`.
  It includes the replay-only trial policy, public contact form, licence
  diagnostics, and unconditional desktop shortcut. The production licensing
  Worker deployment is `2db96058-9faf-4ca6-82ed-e75068dddf0b`; the main-site
  Worker deployment is `d6367f96-5eb7-4b03-9da6-0f8f2d63170f`.

## Reusable activation keys, device history, and replay-only evaluation (2026-08-23)

- Email OTP remains the primary desktop activation method. The redesigned
  startup window uses the Evidence Desk cyan/dark visual language, removes the
  old offline machine-key route, offers a portal-managed key as the alternative,
  and directs a verified account without a purchase to tomaspisar.cz.
- Each active licence may have one reusable `NNNN-LLLL-RRRR` activation key.
  Digits, unambiguous uppercase letters, and unambiguous alphanumerics are
  generated with Web Crypto. D1 stores an HMAC verifier and AES-GCM ciphertext;
  `ACTIVATION_KEY_ENCRYPTION_KEY` is a Worker secret and must never be committed
  or printed. The portal hides the key on every load and offers explicit reveal,
  copy, and destructive regeneration controls.
- Manual key entry inserts separators immediately after the fourth and eighth
  accepted characters and restores the Tk insertion cursor after formatting,
  so the next character stays to the right of the separator. Portal Copy works
  while the key remains masked by retrieving it only for the clipboard action.
- Regenerating a key deactivates only active devices whose activation method is
  `key`; email-activated devices remain active. The portal device table shows
  activation method, activation time, and last activity. Owner-only details put
  app/Windows/architecture, opaque identifiers, key generation, exact IP,
  country, and activity history behind an advanced disclosure. Only already
  deactivated device rows may be deleted.
- Migration `0006_activation_keys_and_device_activity.sql` adds activation-key
  storage, activation method and support metadata, plus device activity. Exact
  IP/country activity is disclosed in the privacy page and removed after 365
  days by a daily Worker schedule. Device deletion removes its detailed history
  immediately while retaining a minimal licence audit event.
- The local 72-hour evaluation is replay-only: camera capture, freeze, replay,
  and at most three standalone video exports remain available. Competition
  setup/board/rosters, verdicts/results, evidence and competition packages are
  forced off and guarded at their command entry points. A persistent banner
  identifies evaluation mode. A separate DPAPI-protected consumed marker makes
  the local trial one-use per Windows profile/machine on a best-effort basis;
  it is not tamper-proof against a local administrator deleting state.
- The website theme defaults to the system preference. Its control cycles
  System -> Light -> Dark and stores the override only under accepted preference
  consent. The preferred future activation upgrade is a short-lived portal/QR
  pairing approval; passkeys are a useful future portal-login upgrade.
- No code-signing change is included. A publicly trusted Authenticode certificate
  is the practical direct-download route; HTTPS, checksums and signed update
  manifests do not by themselves remove browser or SmartScreen warnings. See
  `docs/WINDOWS_CODE_SIGNING.md`.
- The post-payment `/welcome/` page places an amber download safety alert beside
  the installer button. It explains how to keep an uncommon download and use
  SmartScreen's More info / Run anyway path, while telling customers to verify
  the official `files.tomaspisar.cz` source and `LJR_setup.exe` filename.

## Email licensing and customer portal (2026-08-18)

- The authoritative licensing implementation is under `licensing-api/`. The
  production Worker is live at `https://api.tomaspisar.cz`; its live Stripe
  webhook is `/api/stripe/webhook`, and the account portal is served at
  `https://account.tomaspisar.cz/`.
- Production D1 is `longjumpreplay-licenses` (`afd54a54-bccb-494c-ac6d-377b00652c40`).
  Staging has a separate D1 database, `longjumpreplay-licenses-staging`
  (`6e80c8e7-b1da-4f60-9f76-bb3a0505d748`), configured for
  `api-staging.tomaspisar.cz` but awaiting separate test-mode secrets and
  prices before deployment.
- The customer flow is Stripe purchase -> webhook licence creation -> email
  OTP activation -> device-bound signed authorization. Anyone can sign in to
  the portal by email OTP before purchasing; an unlicensed account sees a buy
  prompt, and a later purchase with the same normalized email appears
  automatically. Portal codes are separate from activation codes. The portal
  uses an HttpOnly session cookie, lists licence/devices/invoices, supports
  device deactivation, and opens Stripe Customer Portal.
- Desktop activation sends an email code even before an active licence exists.
  These email-only challenges remain purpose-scoped away from portal login;
  after email verification, the app gives a localized no-active-licence result
  unless a subscription or lifetime licence exists at that point. A customer
  can therefore request a code before checkout and complete activation after
  checkout without weakening the device or plan checks.
- The desktop code-entry step has explicit Back and Activate controls; Back
  clears the pending code and returns focus to the email field without closing
  the activation dialog. The dialog recalculates its requested height when the
  code step opens or closes, so these actions remain fully visible instead of
  being clipped by the email step's initial fixed geometry. Dashboard device
  cards show the local activation time as well as the date. The verification
  code field filters typing and paste input to at most six ASCII digits.
  Transactional verification emails ship as branded HTML
  plus plain text, with cyan `APP ACTIVATION` and amber
  `CUSTOMER PORTAL LOGIN` purpose labels so the requested action is obvious.
- The portal has separate canonical routes: `/login` for password or
  passwordless email
  sign-in and `/dashboard/overview`, `/dashboard/licence`,
  `/dashboard/activation-key`, `/dashboard/devices`, `/dashboard/billing`, and
  `/dashboard/help` for authenticated account categories. `/dashboard`
  redirects to overview. The Worker redirects `/` according to session state,
  prevents authenticated users returning to the login screen, and protects all
  dashboard HTML with no-store responses. A persistent left-side category menu
  marks the active deep link; the small-screen version becomes a horizontal,
  touch-sized navigation strip.
- Portal entitlement display is based on active licence rows, not merely on
  purchase history. A canceled/refunded subscription remains visible as an
  inactive historical licence, while the overview shows no active licence,
  offers repurchase, reports zero available seats, and does not count devices
  belonging to the inactive plan as active.
- Commercial rules are fixed: maximum two devices; lifetime entitlement never
  expires; both lifetime and subscription authorizations refresh every 30 days;
  the app can work offline for 30 days; subscriptions receive seven days of
  grace after the paid period.
- Version 3.3 embeds the production licensing public signing modulus and adds a Licence
  & account panel in Settings linking to the portal. Do not print or commit the
  private signing key, webhook key, Stripe secret, Resend key, or pepper.
- Every frozen customer launch displays the licence check in the startup splash
  and asks the API to confirm that the device and plan are active. A successful
  check refreshes the signed 30-day authorization. Temporary connectivity,
  rate-limit, or server failures may use a still-valid signed authorization so
  an offline venue remains usable; explicit inactive-licence, missing-licence,
  or deactivated-device responses clear it and require activation. Tk updates
  remain on the main thread while the bounded network check runs in a worker.
- Website preferences use consent-gated first-party `site-theme` and
  `site-language` cookies; `ljr-consent` remembers accept/decline and every
  footer exposes Cookie settings so the choice can be changed. Portal auth uses
  a 30-day `ljr-portal-session` cookie with HttpOnly, Secure, SameSite=Lax and
  server-side hashed/revocable sessions. Private API responses are `no-store`.
- The production API/assets deployment has been smoke-tested, but a complete
  purchase-to-email-to-activation rehearsal still belongs on isolated Stripe
  test mode. A working Python 3.12 x64 environment is required before the
  desktop EXE can be rebuilt and release-validated.
- Version 3.3 adds an optional signed-update channel. Startup checks
  `https://files.tomaspisar.cz/latest.json` in a bounded worker while the splash
  remains non-blocking. The updater accepts only the stable LongJumpReplay
  product, an exact HTTPS versioned installer path, a valid RSA manifest
  signature, and matching byte length and SHA-256. Install, Skip this version,
  and Ask later are available; only the exact skipped version is suppressed.
  Update state is stored under `%LOCALAPPDATA%\LongJumpReplay`. The installer
  is launched and confirmed before the app begins shutdown; Inno Setup uses
  `/FORCECLOSEAPPLICATIONS`, writes `updates\update-install.log`, and relaunches
  the installed app. If Windows rejects the launch, the app remains open and
  shows the verified installer path for manual recovery.

## Specialized adjudication architecture (2026-08-13)

- LongJumpReplay is a board-video adjudication appliance, not a replacement for AK2 or a complete athletics office. The primary workflow remains Capture -> Freeze -> frame inspection -> Valid/Foul/Review -> evidence -> next athlete; rankings, qualification/final administration, and official publishing are secondary and must stay modular.
- `src/adjudication.py` is the authoritative attempt-result store. Every frozen or placeholder attempt receives a stable adjudication ID, and verdict updates use a checksummed, fsynced write-ahead journal before the temporary attempt model changes. Atomic snapshots, a backup, journal replay, and recovery warnings protect decisions across crashes and corrupted snapshots.
- Temporary replay media and authoritative decisions have separate lifetimes. Deleting or expiring a recording marks its media unavailable but retains athlete/attempt context, verdict, selected frame metadata, board-line state, optional distance/wind, and evidence paths/hashes.
- Evidence preserves clean camera pixels separately from annotated derivatives and judge metadata. The explicit evidence package exports generic CSV and JSON interchange, a local session report, and available evidence; it never claims AK2 compatibility.
- Roster import is adapter-based (`CSV`, `XLSX`, `JSON`) and follows Parse -> Preview -> Validate -> Confirm -> Commit. Parsing cannot mutate the active roster. AK2-specific behavior must remain behind adapter boundaries and disabled/experimental until an official format or successful AK2 import verifies it.
- Distance and wind are optional manual metadata entered after a Valid verdict in a non-modal strip. All distance entry, board/recordings display, and generic interchange use whole centimetres; wind remains in m/s. Distance is never estimated from the camera. Saving or skipping the post-verdict measurement immediately returns Live and advances to the next athlete without an extra Space action, even when general automatic-advance/return settings are off.
- Right-clicking a Valid Competition Board attempt offers `Enter / edit measurement` and opens a focused popup for centimetres and wind. Popup edits update the durable record and board without changing the current athlete or Live/Replay state; non-Valid and empty cells keep this action disabled.
- The Competition Board is operational context: current/next athlete, attempt, verdict, optional distance, and immediate evidence reopening. Full official result books, complex rankings/tie resolution, result publishing, and speculative hardware integrations are deferred behind the core judging workflow.
- Local-only session reports measure attempts, verdicts, corrections, decision latency, missing evidence, skipped distance, recovery warnings, capture/drop statistics, buffer use, and UI timing. No personal telemetry is sent remotely by default.
- `docs/PRODUCT_STRATEGY.md` is the feature-priority boundary: CORE, USEFUL, DEFER, and REMOVE / AVOID. New competition-management work must be checked against it before it can displace adjudication reliability or performance work.

## Recordings context menu and explicit export (2026-08-13)

- The Recordings tab now supports right-click (and Shift+F10) on a recording with Open recording, Export, and Delete actions, matching the competition-board interaction model.
- Final video exports are explicit operator actions only: use the Recordings footer Export button or the recording context menu. Automatic final exports are not performed; temporary replay media remains in the managed cache so playback and retention continue to work.

## Local trial activation (2026-08-13)

- The standard customer activation dialog starts a machine-bound local 72-hour evaluation directly. It no longer asks for an email, marketing consent, or trial-service registration, so customers do not need Cloudflare, an API deployment, or an always-on computer.
- Local trial state uses the existing protected writable-data store and tracks the same three successful-export limit and clock-rollback guard. The old signed WSGI registration client/service remain available only for an explicitly customized legacy deployment.
- The customer EXE must be rebuilt from this source before distributing the change; existing frozen binaries still contain the previous email/API flow.
- Local-trial tests use a current issue timestamp rather than a historical fixed timestamp, so the 72-hour assertion remains valid as the calendar advances.

## Developer repository layout (2026-08-13)

- Active developer entry points are grouped under `scripts/build`, `scripts/run`, `scripts/setup`, and `scripts/maintenance`. Each moved script resolves and enters the repository root before accessing source, environments, tools, or output paths, so it can be launched from any working directory.
- Secondary documentation is stored under `docs/`; the root retains the primary `README.md`, license/notices, dependency metadata, application entry point, configuration, and developer-agent source-of-truth files.
- PyInstaller metadata lives under `packaging/`. `packaging/LongJumpReplay.spec` resolves source and asset inputs from the repository root and the optional Windows version metadata beside the spec.

## Localization expansion (2026-08-13)

- The language catalog now supports English, Czech, Slovak, Polish, Hungarian, German, Simplified Chinese, Hindi, Spanish, French, Arabic, Bengali, Portuguese, Russian, Indonesian, and Urdu. Settings shows each language by its native name and persists a stable two-letter code.
- English and Czech retain complete translation tables. Every additional locale translates the most frequently used operator controls and safely falls back to English for specialist copy that has not yet received a locale-specific translation; it must never fall through to Czech or expose an internal translation key.
- `src/language_catalog.py` is the single registry for supported codes, native names, selector options, normalization, and per-locale operator translations. Configuration validation, settings, the translator, timeline, video canvases, and competition board all consume that registry.
- Tests enforce the requested Central European languages, the broad world-language set, selector/code round trips, complete core override coverage, English fallback, and rejection of unknown language codes.

## Website Apple-inspired redesign (2026-08-13)

- The correct website checkout is `C:\Users\xpisa\LongJumpReplay\website\tomaspisar.cz`; the earlier `.ai_projects` website tree is separate and was not changed in this pass.
- `website/tomaspisar.cz/overrides.css` now applies an Apple-inspired material layer over the Evidence Desk system: translucent rounded navigation, system-ui body typography, calmer spacing, rounded evidence surfaces, one restrained primary-action treatment, and a frosted screenshot lightbox while preserving the live-cyan/decision-amber workflow language.
- `website/tomaspisar.cz/script.js` now provides scroll-aware header separation, accessible mobile-menu controls with outside-press dismissal, keyboard-operable screenshot opening with focus return from the lightbox, and optional IntersectionObserver reveals using opacity/transform only. Reduced motion and reduced transparency keep the site usable without decorative motion or blur.
- The homepage Featured software card keeps its LongJumpReplay copy and screenshot in separate full-width rows below 650px; the final mobile override in `website/tomaspisar.cz/overrides.css` must remain after the shared desktop product sizing rules to prevent horizontal overlap.
- UI/UX Pro Max's local search helper could not execute because the checkout's Python launcher points to a missing Python 3.12 installation; the persisted website design system and its quick-reference accessibility/motion rules were used instead. No framework or dependency was added.

## Documentation changes (2026-08-12)

- Added `docs/RECOMMENDED_SYSTEM_REQUIREMENTS.md` with a short bilingual hardware/software recommendation for event computers. It is a practical target rather than a formally benchmarked minimum and retains the requirement to test the complete camera setup before an event.
- The owner-only license generator formats machine-code input live as four uppercase hexadecimal groups, filters unsupported characters, and limits input to the 16-character machine identifier. Its final Tk cleanup tolerates a window that has already destroyed the application, preventing a close-time `TclError`.

## Audit changes (2026-08-11)

- Licensing tests now create an isolated temporary test signing key and patch the matching public modulus for their round-trip checks. Build and CI test runs therefore no longer require the ignored production `tools\.license_private_key.json`; the real key remains required only for the owner-only license administration tools.
- Pytest uses a unique per-process temporary root unless the caller supplies `--basetemp`, preventing `pytest-current` cleanup from colliding with folders created by an elevated or different Windows account.
- Pytest also validates Tcl/Tk library paths against the active Python installation before GUI modules load, preventing intermittent `tcl_findLibrary` startup failures in Windows customer-release runs.
- GUI test Tk creation retries transient Tcl/Tk library-initialization errors five times with a short bound, including Windows races that temporarily report an existing `tk.tcl` dependency as unreadable; a genuinely incomplete Python installation still fails explicitly after the bound.
- The clear-recordings GUI regression test waits a bounded period for the synthetic capture buffer to refill instead of treating one fixed scheduler timestamp as a failure.
- GUI shutdown stops capture before the attempt manager, preventing new frames from feeding attempt workers while teardown is already in progress.
- `scripts/run/RUN_TESTS.bat` runs non-GUI tests together and each `tests\*_gui.py` file in a fresh pytest process. All Windows build/test batch entry points use it so Tk interpreters and capture workers cannot leak across GUI test-file boundaries.
- `BUILD_CUSTOMER_RELEASE.bat` invokes its version reader with `-ExecutionPolicy Bypass`, matching the other release PowerShell calls so restrictive machine execution policy does not stop version detection before the build starts.
- The static sales site now uses a runway-control visual system and accurately describes the Capture/Freeze/Replay/Decide workflow. English/Czech copy is valid UTF-8, public download language says Windows installer rather than MSI, and `BUILD_SITE.ps1` reads transformed HTML/CSS with explicit UTF-8 encoding so deployable output cannot reintroduce mojibake. Every page loads the shared SVG `TP` favicon, and the About page uses a four-part bilingual narrative covering approach, focus, process, and current work. The LongJumpReplay product gallery uses the current project screenshots for the main station, recordings list, and competition board; the static fallback images use the same current captures.
- The `website/tomaspisar.cz` source now carries a persisted UI/UX Pro Max design system and an Evidence Desk visual layer: Barlow typography, timing-black/chalk themes, live-capture cyan, review amber, a restrained take-off-line/timecode hero, flat evidence panels, active navigation, SVG controls, declared screenshot dimensions, and keyboard-friendly menu/lightbox behavior. The bilingual content, product metadata, installer link, and dark/light theme persistence remain shared through the existing configuration and script.
- The publish-ready installer is deployed from `website/files.tomaspisar.cz/LJR_setup.exe` and linked as `https://files.tomaspisar.cz/LJR_setup.exe`. The build pipeline emits the versioned `LongJumpReplay-Setup-<major.minor>.exe`, so publishing renames it to the stable unversioned `LJR_setup.exe`; the download URL therefore does not change between releases. The site links come from `installerUrl` in `website/tomaspisar.cz/site.config.js`, which `script.js` applies to every `[data-installer-url]` element, and the hardcoded `href` fallbacks under `website/tomaspisar.cz/download/` must be kept in sync with it.
- `src/config.py` preserves malformed settings as `.corrupt` backups and starts from validated defaults; `config_from_dict` still raises for direct callers that need strict validation.
- `AttemptManager.delete()` protects collecting/encoding/exporting attempts from destructive races. Export copies use temporary destinations before replacement, and cache-size directory scans are throttled and invalidated after cache mutations.
- Encoded replay reads use a bounded per-attempt LRU plus a sequential decoder position. This preserves frame stepping while reducing repeated random seeks during playback/comparison.
- `VideoCanvas` keeps a fixed Tk canvas item set and updates it in place. The timeline remains governed by its existing pooled-item contract.
- Evidence capture resolves the selected attempt frame and writes PNG/JSON artifacts atomically; it must not use `_displayed_bgr` as the source of truth.
- The native `ReplayCoordinator` keeps frozen review bounded by removing the oldest post-freeze frames when the selected frame reaches the retention boundary. Native execution still requires a machine with the .NET SDK.

## Developer workspace cleanup (2026-08-11)

- Removed obsolete Codex onboarding prompts, the redundant customer README source, stale self-test/runtime logs, and the unused file inventory.
- Build outputs, local virtual environments, native `bin`/`obj` folders, caches, and test reports are ignored by Git and are not part of the source tree. The active local `.venv` remains available to the developer but is no longer tracked.
- Packaging now uses `README.md` as the customer readme source and still emits `README.txt` in portable/installer outputs.

## Customer release cleanup (2026-08-10)

- The normal customer interface no longer exposes Diagnostics, operator/setup mode, synthetic test-source selection, advanced troubleshooting settings, or the internal cache-folder shortcut.
- Synthetic capture, self-tests, recovery compatibility, and diagnostic implementation remain available to development and support paths; they are not removed from the runtime code.
- The startup splash no longer shows a developer credit, and the portable customer build no longer copies synthetic or self-test launcher files.
- The initial camera startup overlay still says it is looking for input from all sources. The startup probe checks camera 0 and camera 1 and switches the main live capture to the first working camera; a settings-triggered restart carries the explicitly selected camera index into startup so the overlay identifies camera 0, camera 1, or the configured device.

> Primary handoff document for human developers and Codex. Read this file before changing code.

## 1. Project identity

- **Project:** Long Jump Replay
- **Current source version:** 6.2.8
- **Primary platform:** Windows 11 x64
- **Language:** Python 3.12
- **GUI toolkit:** Tkinter / ttk
- **Video stack:** OpenCV, NumPy, Pillow
- **Physical controller:** Contour ShuttleXpress through HID, with keyboard fallback
- **Purpose:** Live replay assistance for long-jump take-off-board decisions
- **Current maturity:** Functional operator-assistance prototype; not a certified measuring or officiating system

The application shows live camera video while retaining a rolling buffer. An operator can freeze an attempt, inspect it frame by frame, preserve the attempt independently of the rolling buffer, optionally record a decision, and immediately return to live capture. It can also manage athletes and rounds, but competition management can be disabled for a clean judge-only interface.

### Staged native migration status

- The production/event path remains Python 3.12 with Tkinter and OpenCV.
- `native/` contains a compiled .NET 10 WPF migration preview split into Core, Windows Video, Infrastructure, App, and Tests.
- The native preview currently supports a deterministic synthetic source, continuous bounded capture during Replay, Freeze/Live, frame stepping, pause/resume, compatible JSON config reading, and bounded shutdown.
- `MediaFoundationCameraSource` provides friendly-name enumeration, CPU BGRA frame delivery, monotonic timestamps, real-time latest-frame acquisition, and bounded stop/disposal. The preview starts synthetically, lets the operator select a discovered camera, and falls back to synthetic after an open failure. Do not present it as event-ready until negotiated modes, reconnect, encoding, and physical-camera soak tests pass.
- `BUILD_NATIVE_PREVIEW.bat` publishes a self-contained Windows x64 preview folder under `release/`; this improves launch portability but does not promote the preview to the event-ready application.

## 2. Non-negotiable product rules

Preserve these rules unless the product owner explicitly changes them:

1. **Live capture must continue while replay is frozen.** Freeze affects playback, not capture.
2. **An unjudged attempt must not block the next athlete by default.** Returning Live completes the rotation slot as `Not decided` and advances once.
3. **Strict judging is optional.** `competition.require_decision_before_continue` enables it.
4. **Attempt media state, rotation completion, and decision are separate concepts.** Do not merge them again.
5. **The rolling live buffer must not be the only copy of a frozen attempt.** A frozen attempt is pinned, receives post-roll, and becomes a temporary cached video.
6. **The current/open attempt must not disappear during review.** Retention cleanup must protect selected/active media.
7. **The fixed timeline playhead stays visually stable.** The ruler/content moves below it.
8. **Timeline updates must reuse canvas items.** Do not delete and recreate all tick marks every frame.
9. **Expensive redraws are throttled or suspended while moving/resizing the window or interacting with menus.** Capture continues.
10. **Space must always control Freeze/Live even after clicking a button.** Focused widgets must not steal it.
11. **Evidence quality must not be silently reduced by performance presets.** Reduce preview/UI analysis work first. The separate Older PC mode is an explicit operator choice and may retain every second source frame; it must clearly disclose that tradeoff.
12. **The app must close even if a camera backend or worker misbehaves.** Shutdown has bounded waits and emergency release behavior.
13. **All registered interface languages are supported through a deterministic English fallback.** New user-facing strings must go through `src/i18n.py`; frequently used operator controls should also be added to each locale override in `src/language_catalog.py`.
14. **Dark mode controls must remain readable.** Always test combobox popups, selections, disabled text, and focus states.
15. **Competition management must be completely disableable.** Judge-only mode must remain simple.
16. **Take-off Assist may show a Valid/Foul/Review advisory but must never write the official verdict.** A human remains responsible.
17. **The athlete countdown is an operator aid only.** It must not create a result or be persisted in attempt metadata, evidence, or exports.
18. **A stalled camera must not leave post-roll open forever.** Finalize the available partial recording after a bounded monotonic deadline and retain a quality warning.
19. **System pause is a hard capture boundary.** It releases the camera, clears latest/live-buffer frames, blocks judging and timer starts, and creates no new attempt cache. Existing completed attempts are preserved.
20. **Window state and window geometry are distinct.** Remember maximized state separately; convert near-screen floating geometry to a real maximized window instead of opening an almost-borderless normal window.

## 3. Intended operator workflow

### Default optional-judging workflow

1. Camera runs and fills the rolling buffer.
2. Operator presses **Space**.
3. App creates an attempt at the current freeze timestamp and changes playback to replay.
4. Operator reviews with Left/Right or Shuttle jog wheel.
5. Operator may set `Valid`, `Foul`, or `Review`, but this is optional.
6. Operator presses **Space** again.
7. App returns to Live.
8. If the attempt has no verdict, it remains `Not decided`.
9. Its rotation slot is marked complete exactly once.
10. Competition session advances to the next athlete/round.
11. The next Freeze must work immediately.

### Strict workflow

When `competition.require_decision_before_continue` is true, Return Live may be blocked until a non-default decision is recorded. This mode is not the default.

## 4. Competition model

### Groups

- Internal group names: `Boys`, `Girls`
- Both can be enabled independently.
- Active group is stored in `competition.active_group`.

### Qualification order

For 8 athletes and 3 attempts:

```text
Round 1: 1, 2, 3, 4, 5, 6, 7, 8
Round 2: 1, 2, 3, 4, 5, 6, 7, 8
Round 3: 1, 2, 3, 4, 5, 6, 7, 8
```

The rotation is round-major, not athlete-major. Per-athlete attempt overrides are supported.

### Final round

- Optional.
- Default finalists: 8.
- Default extra attempts: 3.
- Finalists are selected manually because this application does not measure jump distance.
- Supported order modes: `same`, `reverse`, `manual`.

### Decision values

Defined in `src/models.py` as `AttemptDecision`:

- `Not decided`
- `Valid`
- `Foul`
- `Review`
- optional special results such as Passed / DNS / Withdrawn / Reattempt where enabled

Do not reuse `Pending` as a decision. `Pending` belongs to media/process state, not verdict.

### Competition board

Rows are athletes; columns are attempts. Soft colors are secondary cues; text/symbols remain primary for accessibility.

Every matrix cell is a single-click target. Clicking a cell containing a recording opens that exact attempt without changing the active rotation athlete; clicking an eligible empty cell selects that exact numbered attempt as the next recording target. The clicked cell owns the sole blue focus outline and uses a low-cost, smoothly interpolated light-accent pulse until navigation continues. Disabled cells retain the configured qualification/final-round rules. The exact-cell target is runtime-only, clears after the slot is filled or ordinary athlete navigation changes, and must not alter existing judging decisions or rotation completion. With automatic rotation enabled, a successful Freeze immediately projects the next round-major target (same attempt for the next athlete, wrapping from the final athlete to athlete 1 of the next attempt); returning Live commits the normal rotation to that same target.

- `✓` Valid
- `×` Foul
- `?` Review
- `●` completed, Not decided
- `–` Passed
- `DNS` Did not start
- `W` Withdrawn
- `↻` Reattempt

## 5. Runtime data flow

```text
Camera / synthetic / file source
        ↓
CaptureEngine capture thread
        ↓ latest raw frame
LatestFrameStore ───────────────→ Live preview
        ↓ encoder queue
JPEG encoder worker
        ↓ FramePacket(timestamp_ns, frame_index, jpeg_bytes)
TimeRingBuffer (rolling RAM buffer)
        ↓ Freeze
AttemptManager pins pre-roll + collects post-roll
        ↓
Temporary MP4 + JSON metadata in cache
        ↓
Replay / evidence PNG / exported MP4 / event package
```

### Timebase

- Internal sequencing uses monotonic nanosecond timestamps.
- Frame indexes are retained for frame stepping and evidence metadata.
- Export FPS is estimated from packet timestamps and normalized for common rates such as 120, 60, and 59.94.

## 6. Threading and shutdown

Tkinter must only be touched on the main GUI thread.

Background work includes:

- camera capture;
- JPEG encoding;
- attempt post-roll collection;
- temporary MP4 encoding;
- export copy/encoding;
- Take-off Assist analysis;
- Shuttle HID polling.

Communication back to the GUI uses queues and scheduled polling. Do not update widgets directly from workers.

`MainWindow.close()` coordinates shutdown. New workers must:

- have an explicit stop signal;
- avoid indefinite blocking;
- support a bounded `join`/shutdown timeout;
- not prevent process exit if the hardware driver is stuck;
- be covered by a close-during-work test.

## 7. Source map

### Entry point

- `app.py`
  - parses CLI arguments;
  - resolves portable config paths;
  - runs the GUI;
  - contains the headless synthetic self-test.

### Core modules

- `src/athlete_timer.py`
  - monotonic, testable athlete countdown controller;
  - READY, RUNNING, STOPPED, and EXPIRED lifecycle;
  - contains no Tkinter, attempt, judging, or persistence dependencies.

- `src/main_window.py`
  - main application composition and orchestration;
  - menu, toolbars, layouts, status, decisions, competition flow, clear-cache dialog, export, recovery, diagnostics, shutdown;
  - large file; prefer extracting focused components rather than adding more unrelated logic indefinitely.

- `src/config.py`
  - all config dataclasses;
  - validation;
  - migration from older config files;
  - performance presets;
  - atomic JSON save.

- `src/models.py`
  - immutable-ish packets and domain models;
  - attempt state, decision, markers, session metadata, timeline model.

- `src/capture.py`
  - `SyntheticSource`, `OpenCVCameraSource`, `VideoFileSource`;
  - `CaptureEngine` and latest-frame storage;
  - camera reconnect and encoding pipeline.

- `src/camera_devices.py`
  - enumerates friendly Windows Camera/Image PnP names without adding a runtime dependency;
  - maps displayed `index · name` labels back to the existing OpenCV `device_index`;
  - preserves a configured-index fallback when enumeration is unavailable or a device is missing.

- `src/ring_buffer.py`
  - thread-safe time-based JPEG packet ring buffer;
  - duration and memory limits;
  - timestamp lookup and snapshots.

- `src/attempts.py`
  - pinned attempt lifecycle;
  - pre-roll/post-roll;
  - temporary MP4 generation;
  - metadata and cache recovery;
  - selection, deletion, retention, export requests.

- `src/playback.py`
  - playback mode and frame/timestamp navigation.

- `src/exporter.py`
  - packet decoding;
  - FPS estimation/normalization;
  - MP4/AVI writer fallback;
  - PNG saving.

### UI modules

- `src/video_canvas.py`
  - video rendering, zoom/pan;
  - guide line and board ROI editing;
  - defers expensive render during window interaction.

- `src/timeline.py`
  - fixed-playhead professional timeline;
  - recycled canvas items;
  - coalesced updates;
  - overview/detail navigation and zoom.

- `src/competition_board.py`
  - athlete × attempt matrix.

- `src/settings_dialog.py`
  - 16-category modal settings window;
  - scrollable content with fixed Apply footer;
  - descriptions and performance-impact badges.

- `src/competition_wizard.py`
  - quick setup for a new competition or judge-only mode.

- `src/theme.py`
  - ttk style definitions and dark/light/system theme support.

- `src/i18n.py`
  - complete English/Czech translation dictionaries, locale-aware translator, and deterministic English fallback.

- `src/language_catalog.py`
  - supported language codes and native names;
  - settings selector conversion and language normalization;
  - core operator translations for additional world languages.

### Input and analysis

- `src/hotkeys.py`
  - application-wide key routing that outranks focused button behavior.

- `src/shuttle_hid.py`
  - Contour ShuttleXpress HID enumeration, packet parsing, poller;
  - keyboard fallback remains important for machines where the vendor driver owns HID access.

- `src/takeoff_assist.py`
  - ROI-local motion peak detection;
  - returns a candidate frame and confidence only.

### Portability

- `src/portable_paths.py`
  - source vs PyInstaller path handling;
  - writable data directory selection;
  - config provisioning and crash-log path.

## 8. Configuration structure

The default file is `config.json`. Important sections:

- `general`: language, confirmations, tooltips
- `camera`: source, device index, dimensions, requested FPS, FOURCC, backend, reconnect
- Camera settings show Windows friendly device names while retaining the OpenCV index internally. Selecting the File source enables a directly editable video path and a native file picker; the saved path is opened by `VideoFileSource` after restart.
- `buffer`: rolling duration, JPEG quality, encoder queue, RAM cap
- `attempts`: pre/post-roll, retention, max count/cache, temporary codec
- `athlete_timer`: integer countdown duration from 1 to 600 seconds (default 60)
- `competition`: groups, athlete counts, attempts, decisions, final round, optional features
- `display`: theme, layout, visible panels, guide, ROI, comparison
- `performance`: preset and GUI refresh controls
- `timeline`: detail range and frame snapping
- `takeoff_assist`: candidate analysis settings
- `export`: directories, codec, evidence options
- `hotkeys`: configurable action bindings
- `shuttle`: HID identifiers, action mapping, debounce

The current default camera requests:

```text
1280 × 720, 120 FPS, MJPG, DirectShow, device 0
```

Normal launches use the saved `camera` source, and new configurations default to Camera. The `--synthetic` CLI option is a transient test override: automatic config saves preserve the operator's saved source choice instead of replacing it with Synthetic.

A webcam may negotiate a lower real rate. Requested FPS is not proof of actual FPS; use capture diagnostics.

### Config compatibility

- Use dataclass defaults for new fields.
- Extend `_deep_update` migration behavior rather than breaking old JSON files.
- Validate every new setting in `AppConfig.validate()`.
- Save atomically through `save_config()`.
- Never make a missing new field crash a 2.2/2.3 user config.

## 9. UI layouts and controls

### Judge-station visual hierarchy

The native Tk judge workspace keeps camera input, acquisition, capture processing, playback, competition and decision state visible separately. The competition strip reads the reviewed athlete from the attempt's adjudication snapshot when available and uses the live rotation for the current and next athlete. The configurable competition banner is enabled in new configurations.

Replay, timeline and projection reuse their existing canvases and frame paths. Video borders stay neutral and Takeoff Assist appears in the review feedback area as an advisory with a detection score. The fixed-playhead timeline draws candidate-frame markers and the analysis range from existing attempt metadata. Projection identifies whether its displayed frame is linked to replay or belongs to the independent live-side reference. The side pane contains Captures, Competition Board, and Projection. Capture actions consume space only outside Projection, with destructive actions in the capture overflow menu. The compact ttk control row groups playback, equal-weight verdict actions, and verdict feedback. The athlete and technical information share one header. A single footer pins capture statistics when room permits and cycles through overflowing operator messages.

The operating-system Tk menus expose competition setup and Atletika.cz import, review, camera input, calibration, and diagnostics. Atletika.cz can load published result tables or registration tables. A direct event link supports meetings outside the site's current calendar range. Calibration uses separate board and line tools, followed by a legal-side check before saving. Automatic verdicts remain an opt-in Takeoff Assist capability and require clear evidence in consecutive calibrated frames; ambiguous advisories retain an undecided attempt.

Settings is a decorated Tk dialog with a ttk Notebook and a fixed Apply footer. Each page is built when selected. Search can reveal an advanced tab temporarily, including in Simple view. Form rows put the label and impact badge before the control and optional description. Long pages retain a vertical scrollbar. Licence includes a localized Check for updates action through the same signed stable-channel checker as Help.

The keyboard navigation strip inside the Competition Board tab shows its projected next athlete number and attempt; the standalone special-results/More button, old Boys/Girls selector, and Previous/Next buttons must not return. Special results remain available through board/recording context actions and configured shortcuts. Recorded cells and eligible cells in the current competition phase are focusable. Vertical arrows stay in the same round column and skip ineligible cells. Automatic advancement anchors at the exact completed cell and persists the exact next pending cell in session state. While the Competition Board tab is selected and visible, Up and Down move the persistent blue, softly pulsing board focus. Left and Right remain available for frame stepping. Enter opens recorded content or selects an empty cell. Space always remains Freeze/Live. Modified arrows and all unrelated configured shortcuts keep their normal actions. Freeze keeps the board's active outline on the recorded athlete/attempt throughout judging; only a successful return to Live advances it to the next rotation cell. Right-clicking either a recorded or eligible blank cell exposes all decision variants. Choosing a status on a blank cell creates a metadata-only, zero-frame placeholder without changing the current athlete; Delete attempt content is enabled only when a record exists.

Supported layouts:

- `replay_pip`
- `side_by_side`
- `replay_only`
- `live_only`
- `comparison`
- `board_detail`

Core default hotkeys:

- Space: Freeze / Live
- Home: Return Live
- Left / Right: frame step
- Ctrl+PageUp / Ctrl+PageDown: previous / next attempt
- Alt+Left / Alt+Right: previous / next athlete
- N / V / F / U: Not decided / Valid / Foul / Review
- Ctrl+Delete: clear temporary recordings
- A / B / T / L: attempts / board / timeline / live preview
- F11: fullscreen
- G: guide
- C: comparison
- Ctrl+N: Competition Wizard
- Unassigned by default: Start / stop athlete timer (`timer_toggle`)

All bindings are configurable. Tests must cover that Space still works with a focused button.

### Athlete timer lifecycle

- READY displays the full configured duration and blinks only the READY text every 500 ms.
- READY starts only on an explicit timer click or configured timer hotkey while playback is Live.
- RUNNING uses monotonic elapsed time and rounds the visible remainder up to whole seconds. It is amber from 10 through 1 and red at expired `00:00`.
- RUNNING stops only on an explicit timer action or after a successful Freeze. A Freeze with no live frame leaves it running.
- STOPPED and EXPIRED restart from the full configured duration on the next valid timer action.
- A successful Replay-to-Live transition, a manual athlete change, or an applied duration change resets to READY without starting.
- The timer remains visible when competition management is disabled and never changes judging, capture, recording, rotation, or attempt metadata.

## 10. Timeline performance contract

Do not regress these properties:

- fixed central playhead;
- content scrolls beneath it;
- canvas objects are created once and reused;
- requests are coalesced with idle/scheduled updates;
- update rate is limited by the performance profile;
- the visible timeline can raise the main UI scheduler above preview FPS when media is active;
- with no incoming frames or active replay the UI checks events and the athlete timer at 12 Hz, updates camera feedback on state changes, and skips the empty timeline and recording list;
- hidden or suspended timeline does no expensive work;
- dragging and overview seeking remain responsive;
- window move/resize suspends expensive rendering and resumes with the latest frame.
- the compact fixed-playhead ruler shows available recording intervals and jump-frame marks on the same wall-clock scale. Capture selection uses the recordings list and competition board;
- interaction guidance is a dedicated layout row below the canvas, so it cannot be clipped by the ruler height or paned-window sash.

When changing timeline code, run both logic and GUI tests plus `tools/benchmark_timeline.py`.

## 11. Performance philosophy

### Runtime observability

- Source and portable runs write a rotating `LongJumpReplay-runtime.jsonl` beside the active config: 2 MB per file with three backups.
- Logs cover application/camera lifecycle, reconnect errors, Freeze success/failure, Live return, decision changes, system pause/resume, shutdown duration, unhandled worker exceptions, and fatal startup failures.
- Help > Diagnostics reports bounded UI tick average, p95, maximum, stalls at or above 100 ms, and uptime alongside capture/buffer statistics.
- Runtime diagnostics are operational data only and must never be copied into attempt metadata, evidence, or exports.
- `tools/soak_diagnostics.py` and `RUN_STABILITY_CHECK.bat` provide a repeatable synthetic capture report. Passing requires at least 90% of requested synthetic FPS, zero queue drops, zero encoder failures, and no remaining capture workers.

The PC fan/noise is a real product concern. Performance presets are:

- `quiet`
- `balanced` (default)
- `high`
- `evidence`
- `custom`

Settings with performance consequences display Low / Medium / High / Very high impact labels.

The explicit Older PC mode is stronger than the ordinary Quiet presentation preset. It applies Quiet UI rendering, a 15-second/1 GB live buffer, JPEG quality 72, a 64-frame encoder queue, 128-pixel assist analysis, and `store_every_nth_frame = 2`. Camera capture remains at the configured FPS, so a 120 FPS source yields a 60 FPS retained replay. It is available only through Settings.

Optimization order:

1. reduce preview refresh rate;
2. reduce timeline/status/list refresh rate;
3. lower preview render scale;
4. pause hidden panels;
5. reduce work while minimized;
6. throttle Take-off Assist analysis resolution;
7. preserve original buffered/evidence quality unless the operator explicitly changes it.

Do not tie UI preview FPS to capture FPS. A 120 FPS recording can have a 30–60 FPS preview.

## 12. Storage and portable behavior

Relative paths normally include:

- `cache/` — temporary attempts and metadata
- `exports/` — manually exported videos
- `evidence/` — raw/annotated evidence images and sidecar metadata
- logs/config in the writable application data directory when the EXE folder is not writable

`Clear temporary recordings` must not delete exported MP4 or evidence files.

The portable folder build is preferred over one-file:

- faster startup;
- easier diagnostics;
- fewer antivirus false positives;
- more predictable codec/DLL behavior.

The Windows build scripts detect a stale `.venv` whose interpreter points to a different machine, leave it untouched, and create a fresh `.venv-build-*` Python 3.12 environment. Single-file builds disable UPX compression to reduce bootloader/antivirus extraction failures. The portable folder remains the supported customer path when Windows cannot unpack a one-file executable.

The portable PyInstaller spec uses `COLLECT`/`exclude_binaries=True` so `scripts/build/BUILD_PORTABLE.bat` produces and tests `dist\LongJumpReplay\LongJumpReplay.exe`; it must not regress to an untested one-file `dist\LongJumpReplay.exe`.

Single-file build commands write generated specs under `build\generated`; they must not overwrite the portable `packaging/LongJumpReplay.spec`.

## 13. Tests and verification

### Standard Windows development commands

```powershell
.\.venv\Scripts\Activate.ps1
python -m pytest
python app.py --self-test
python app.py --synthetic --windowed
```

### Important regression scenarios

Always test changes affecting workflow against:

1. Freeze → review → Live without verdict → next athlete → Freeze again.
2. Strict decision mode still blocks when enabled.
3. Athlete rotation after all athletes completes the next round.
4. Final round uses selected finalists and configured order.
5. Space works after clicking any button.
6. Attempt remains accessible beyond live-buffer expiry.
7. Clear live buffer does not stop capture.
8. Clear unresolved does not delete exports/evidence.
9. Close from Live.
10. Close during post-roll.
11. Close during MP4 encoding/export.
12. Timeline item count does not grow during updates.
13. Dark/light combobox popup text remains readable.
14. Apply footer is visible on every Settings page.
15. Menu interaction does not rebuild the menu or freeze capture.
16. Timer click and configured hotkey share the same action, and starts outside Live are rejected.
17. Successful/failed Freeze, Replay-to-Live, manual athlete change, and runtime duration application preserve the timer lifecycle above.
18. Timer READY blinking, warning/expired colors, translations, and far-right header layout remain correct in light and dark themes.
19. A stalled post-roll finalizes partial media with a warning instead of remaining Collecting.
20. Strict-mode deletion enters a consistent Live state without completing the deleted rotation slot.
21. Clear-recording Live transitions reset runtime-only review aids through the centralized Live path.
22. Dangerous capture sampling, display, analysis, export, duplicate-hotkey, file-source, and device values are rejected during config validation.
23. English and Czech translation dictionaries expose the same keys.
24. Older PC mode preserves configured camera FPS, applies bounded low-resource values, validates successfully, and is loadable from Settings.
25. Main-screen pause stops and resumes capture, clears the live buffer/latest frame, blocks Freeze and timer actions, and leaves existing attempts intact.
26. Near-screen saved geometry opens maximized while ordinary reduced geometry stays restored.
27. Camera Settings enumerates friendly names, keeps a read-only `index · name` selector, and writes the selected numeric OpenCV index back to configuration.
28. When the Competition Board tab is selected, plain arrows navigate cells from every child focus target and never step frames; Enter activates the cell, while Space still controls Freeze/Live. Recordings restores normal frame stepping immediately.
29. Status text and timeline guidance retain full layout rows at reduced window heights, and the visible timeline scheduler reaches the selected refresh target.
30. Every Settings row has a localized description; the Show setting descriptions checkbox hides and restores the Description column immediately.
31. Freeze keeps the active board cell on the attempt being judged, and return to Live advances it exactly once.
32. Eligible blank board cells accept right-click decisions as zero-frame placeholders; repeated edits update the same record and deletion stays disabled until content exists.

### Headless note

Tkinter GUI tests require a display. On Windows, run them normally in an interactive desktop session. On Linux CI, use `xvfb-run -a python -m pytest`.

### Current handoff verification

For release 3.3.8, the Windows source suite passed **149 tests**, the 17 isolated GUI modules passed **56 tests**, the website suite passed **17 tests**, and the licensing Worker passed **19 tests** plus TypeScript checking. Source and frozen synthetic pipeline self-tests both completed attempt MP4/export with no remaining workers before the Inno Setup installer was built. This does not replace visual GUI inspection on the fresh VM, a four-hour soak, physical webcam/120 FPS camera, full native feature parity, and actual ShuttleXpress testing.

## 14. Build and release

Wrangler state created under `scripts/release/.wrangler/` is machine-local deployment cache and must remain ignored; release scripts and manifests are versioned, but generated Cloudflare account cache is not.

### Collaboration authorization

- The project owner has authorized Codex to make all in-scope LongJumpReplay edits and install required build tools without repeated approval prompts.

### Customer installer and updates

- `scripts\build\BUILD_RELEASE.bat` is the supported 3.3 portable payload entry point. It runs source and GUI tests plus source/frozen self-tests before refreshing the exact `release` directory.
- `scripts\build\BUILD_INSTALLER.bat` compiles `packaging\LongJumpReplay.iss` with Inno Setup. It preserves the 3.1 AppId and installs under `Program Files\LongJumpReplay` with Start Menu, Desktop, Add/Remove Programs, uninstall, and in-place upgrade support.
- Frozen runtime state remains under `%LOCALAPPDATA%\LongJumpReplay`, so installation and upgrades do not require writing to Program Files.
- The previous offline machine-bound customer key route is retired and is no
  longer reachable from startup. Paid customer activation uses email OTP or the
  reusable portal key; both result in the same server-issued, device-bound
  signed authorization. Shared RSA primitives remain because trial,
  authorization and updater signature verification still depend on them.
- The first-run license dialog is independent of the withdrawn Tk root, centered, raised, focused, and temporarily topmost so frozen Windows launches cannot wait invisibly for activation.
- The static sales site is under `website`; edit `website\site.config.js` to change the contact email, price, domain, or installer URL, then run `website\BUILD_SITE.ps1` to create the deployable `website\dist` folder. The build must preserve UTF-8 for Czech copy and symbols, rewrite source-only asset paths, and keep the 390 px mobile layout free of horizontal overflow.

### Source setup

- `scripts/setup/INSTALL_WINDOWS.bat`

### Run

- `scripts/run/RUN_SYNTHETIC.bat`
- `scripts/run/RUN_CAMERA.bat`
- `SELF_TEST.bat`

### Portable release

- `scripts/build/BUILD_PORTABLE.bat`
- output: `release\LongJumpReplay-3.3.0-Windows-x64.zip`

### Single EXE

- `BUILD_SINGLE_EXE.bat`
- supported, but not the recommended distribution format.

### Inno Setup installer and R2 publication

- `scripts\build\BUILD_INSTALLER.bat` is the one-click installer entry point. It rebuilds the tested portable payload, derives the version from `src/__init__.py`, generates Windows file metadata, and writes `release\LongJumpReplay-Setup-<semantic-version>.exe` plus its SHA-256 sidecar.
- `scripts\release\PUBLISH_RELEASE.bat` signs `latest.json`, verifies it locally, uploads and downloads immutable versioned R2 objects for hash verification, updates `LJR_setup.exe`, then publishes `latest.json` last. `ROLLBACK_RELEASE.bat <version>` restores an already verified archived release.
- `packaging\.update-signing-private.pem` is ignored and must be backed up offline. `src\update_public_key.py` is the corresponding embedded public key. This update key is separate from the authorization signing key.
- The website reads the signed channel metadata for its displayed version and versioned installer URL, while retaining `LJR_setup.exe` as a no-script fallback. See `docs\RELEASING.md`.

### GitHub Actions

- `.github/workflows/build-windows-exe.yml`
- runs tests, source self-test, PyInstaller build, frozen self-test, artifact ZIP.

Before a release:

1. run all tests;
2. run source self-test;
3. test synthetic GUI manually;
4. test actual camera and actual FPS;
5. test Shuttle jog/ring/buttons;
6. build portable release;
7. run frozen self-test;
8. extract release ZIP into a clean folder and launch it;
9. verify config, cache, export, evidence, and crash-log paths;
10. update version in README, build scripts, PyInstaller metadata, workflow, changelog, and filenames consistently.

## 15. Known limitations and unverified areas

- Not certified by World Athletics or a national federation.
- Does not measure jump distance.
- Finalists are selected manually unless future distance entry/import is added.
- OpenCV camera property requests may be ignored by drivers.
- Real 120 FPS depends on camera mode, exposure, USB bandwidth, driver, codec, and computer.
- Direct Shuttle HID may be unavailable when the Contour driver claims the device; keyboard profile fallback is intentional.
- Synchronization of multiple cameras is not implemented and is currently out of scope.
- Automatic Valid/Foul classification is intentionally not implemented.
- Windows EXE must be built and tested on Windows; PyInstaller is not a cross-compiler.
- Some hardware/codec failures can only be reproduced on the target machine.

## 16. Coding conventions

- Python 3.12 compatible syntax.
- Use type hints for new public functions and nontrivial data structures.
- Prefer dataclasses for configuration/domain data.
- Keep GUI calls on the main thread.
- Use queues/events for worker communication.
- Use `time.monotonic_ns()` for runtime sequencing.
- Avoid unbounded queues and unbounded joins.
- Do not perform disk I/O, camera probing, or video encoding inside GUI callbacks.
- Keep user-visible strings out of widgets and in `src/i18n.py`.
- Add a short description and performance-impact level for every new setting that can affect CPU/GPU/RAM/disk/UI responsiveness.
- Preserve backward config compatibility.
- Add tests before or alongside fixes.
- Never claim a Windows/hardware path was tested unless it actually was.

## 17. How Codex should work in this repository

Before editing:

1. Read `AGENTS.md`, this file, and the relevant source/test files.
2. Run `git status` and do not overwrite unrelated user changes.
3. Run the smallest relevant test first.
4. Explain the root cause before large refactors.
5. Prefer focused changes over rewriting working subsystems.

After editing:

1. Run affected unit tests.
2. Run the full test suite.
3. Run `python app.py --self-test` for pipeline-affecting changes.
4. Manually run `python app.py --synthetic --windowed` for GUI changes.
5. Update this knowledge file for every project change. Add a concise note describing what changed and update the relevant existing section when architecture, workflow, guarantees, testing, setup, or known limitations are affected.
6. Update `CHANGELOG_*.md` for user-visible changes.

Do not:

- remove optional-judging behavior;
- reintroduce live-buffer expiry for selected attempts;
- make Take-off Assist authoritative;
- update Tk widgets from worker threads;
- lower evidence quality through a preset without explicit user intent;
- silently delete exported or evidence files;
- block shutdown indefinitely;
- add untranslated strings;
- rebuild menus/timeline canvas objects every frame.

## 18. Suggested next engineering work

The prepared implementation sequence is maintained in `docs/IMPLEMENTATION_ROADMAP.md`. It intentionally keeps athlete names, clubs, distances, and broader meet management out of scope.

Highest-value future work, in rough order:

1. Break `src/main_window.py` into focused controllers without changing behavior.
2. Add an in-app camera capability scanner that enumerates actual supported resolution/FPS combinations rather than only testing requested values.
3. Add richer event/session persistence and crash-recovery tests on Windows.
4. Improve numbered attempt-rotation presets without adding athlete identity or distance management.
5. Profile CPU usage on weak and strong Windows laptops and tune presets from real measurements.
6. Add Windows-native UI automation smoke tests for menus, dark combobox popups, window move/resize, and shutdown.
7. Validate the physical 120 FPS camera and ShuttleXpress before any official event usage.

## 19. Recent UI workflow changes

- Video zoom rendering crops the source to the visible canvas region before resizing. The virtual full-image bounds still drive pan, guide, and ROI geometry, while OpenCV/Pillow temporary images remain approximately viewport-sized instead of growing with zoom up to 10×.
- Startup respects the saved visibility of recordings, Competition Board, timeline, live preview, and status bar. A visible timeline waits for mapped window geometry and clamps its pane to usable bounds while preserving larger valid saved heights. Invalid transient sash measurements cannot prevent bounded Exit.
- The Competition Wizard opens directly into its five-step setup flow without a teaching or simulated-practice path. Setup uses Simple event, Qualification + final, and Judge-only replay templates; adapts its pages to the chosen format; validates dependencies inline; keeps optional judging as the default; requires an explicit Keep/Clear decision for existing temporary recordings; and shows non-blocking capture/buffer/cache readiness with Settings and camera-help handoffs. Wizard results contain only `CompetitionConfig`, which is merged into the latest `AppConfig` so Settings changes made while the wizard is open cannot be reverted.
- Settings and Competition Board scrolling now handle Windows and Linux wheel/button events consistently, refresh scroll regions after content changes, and use themed scrollbar states. Settings Hotkeys puts Defaults above the table; double-click changes a row and the right-click menu restores one default with duplicate protection. A first-run guided tutorial is persisted in `general.onboarding_completed` and can be reopened from General settings. Applying camera/live-buffer changes asks whether to restart immediately; the relaunch preserves the script or frozen executable arguments. Board guide width is passed to all video canvases and evidence overlays instead of using a fixed preview width.

- Judge controls are grouped into frame review and judging categories. The four verdict buttons use equal widths and the shared neutral/green/red/amber judge variants with a persistent selected state; board setup is handled by the startup calibration editor rather than a bottom-right control.
- Verdict controls are greyed whenever there is no active frozen attempt to judge (including Live and system-paused states).
- Competition-board scrolling handles Windows and Linux wheel events, including horizontal Shift-wheel scrolling, while preserving keyboard cell navigation.
- Attempt export uses one modeless status-bar indicator: it begins indeterminate while the requested attempt is still encoding, then switches to real copied/total bytes as soon as the temporary MP4 size is known. Camera pause/resume feedback is delayed briefly so fast transitions do not flash, and synchronous recording clearing has no progress bar.
- Camera startup and resume use one modeless indeterminate overlay because frame-arrival progress cannot be measured. The status bar no longer animates at the same time. After the existing ten-second bound, the overlay is replaced by Try again and Help with source/index, permissions, competing-app, capture-mode, and diagnostic guidance.
- The packaged application uses PyInstaller's boot splash with the unchanged `assets/long_jump_splash.png` artwork before Python initialization, then closes it only after the detailed Tk startup window paints. Source launches begin with the detailed Tk window after Python/Tk initialization.
- `py app.py --splash-preview` opens that splash by itself for visual review and exits when the user presses Escape; it does not start camera, shuttle, buffer, or attempt workers.
- Startup uses typed progress events and two determinate bars only for its real overall/current-task hierarchy: settings/logging 0–10%, components 10–30%, licence/update checks 30–50%, interface construction 50–90%, and services/readiness 90–100%. It never advances from elapsed time or reaches 100% before the main window paints and required workers start.
- Startup phase history is available through a keyboard-reachable Details disclosure. Only `general.progress_details_expanded` is persisted; history and diagnostics are not. Fatal startup failures stop the bar and offer Open log and Exit without showing a stack trace in the window. Before activation opens, the painted startup window remains visible for at least two seconds; time already spent loading and checking the licence counts toward that minimum.
- Email and reusable-key activation use modal indeterminate bars that visibly move while the server is processing because response duration cannot be measured truthfully. Update downloads use real bytes, checksum/preparation phases, stable rate/remaining-time details after a reliability window, and safe cancellation that removes `.partial` files and restores dialog controls.
- The main control dock has one larger Freeze/Live toggle. Frame review and judging buttons are enabled only for a frozen attempt and use the same disabled/faded treatment; Not decided uses a neutral pending style rather than black. Board Setup is a matching labeled group, and the system pause button/mode badge share a fixed width.
- The athlete countdown duration is managed in a dedicated Athlete timer settings category with a Low performance-impact badge.
- On the Competition Board, Up/Down may move between athlete rows; Left/Right are reserved for replay frame stepping after Freeze and never change the selected attempt column.
- Export, Delete, and Clear all temporary recordings share one equal-width muted action row. Board calibration position/size fields are intentionally absent from Settings and are changed in the guided four-corner editor. All application-owned dialogs use the current ThemeManager palette.

## 20. Build entry points

- `scripts\build\BUILD_INSTALLER.bat` is the one-click customer installer command. Existing content in the exact `release` folder is replaced only after source and GUI checks plus source/frozen self-tests succeed.
- `scripts/build/BUILD_RELEASE.bat` invokes `scripts/build/BUILD_PORTABLE.bat --folder-only`, validates the tested payload, and adds `LICENSE.txt`. Its only distributable output is the loose `release/LongJumpReplay` application folder; it must not create `ProductFinal`, a ZIP, or a checksum sidecar. Pass `--no-pause` for automation.
- `scripts\release\PUBLISH_RELEASE.bat` is the production publication entry point. It publishes immutable versioned R2 objects, verifies downloaded bytes, refreshes the stable alias, and exposes the signed manifest last.
- The loose `release/LongJumpReplay` payload includes `LongJumpReplay.exe`, the complete `_internal` runtime tree, `README.txt`, `LICENSE.txt`, and the frozen self-test report.
- The payload can be copied beneath `C:\Program Files\LongJumpReplay`, but the application still uses `%LOCALAPPDATA%\LongJumpReplay` for writable per-user configuration, license data, cache, exports/evidence, runtime logs, and crash logs. Program Files is therefore not the only storage location; do not remove the AppData directory after installation.

## 21. Definition of done for changes

A change is done only when:

- the requested behavior works;
- existing core workflows remain intact;
- tests cover the regression where practical;
- full tests pass;
- GUI changes are manually inspected in light and dark modes;
- performance-sensitive changes are profiled or at least benchmarked;
- shutdown still leaves no workers;
- documentation/config migration is updated;
- `PROJECT.KNOWLEDGE.md` records the change;
- claims clearly distinguish simulated tests from real Windows/hardware tests.

## 22. UI consistency update (2026-08-10)

- Hotkey capture uses Tk's platform-specific Alt state mask: on Windows, Num Lock no longer turns a plain key such as `v` into `Alt-v`, while genuine Alt combinations remain supported.
- The recordings footer keeps Export, Delete, and Clear all temporary recordings in one equal-width, muted action row beside the recordings list.
- Settings no longer edits guide/ROI positions or dimensions numerically. Those values remain owned by the guided Board calibration editor; Settings keeps visibility and line-width controls plus plain-language guidance.
- Performance profiles now have an explicit selection flow and explain that normal profiles change presentation/analysis workload without changing camera capture or evidence quality. Older PC mode remains the explicit frame-dropping trade-off.
- Application-owned message and confirmation dialogs use shared themed ttk content, including dark-mode confirmations and diagnostics. Startup splash presentation is instantaneous on entry and exit.
- Hotkey Settings places Defaults above the table; row editing is by double-click and per-row reset is available from the themed context menu.
- Recordings-tab actions are state-aware: Export/Delete are muted and disabled without a selected capture; Clear all temporary recordings is red only when temporary attempts exist. Clearing all resets the competition board focus and current target to athlete 1, attempt 1.
- Export/Delete now follow the explicit capture selected in either Recordings or Competition Board. Clicking an empty board cell clears that action target immediately, so an older replay cannot be exported or deleted accidentally.
- Settings explanatory content is responsive: the plain-language glossary uses two columns of term cards, while hero, row, performance, and calibration descriptions wrap to their actual available width. Settings section columns now expand evenly so help text and controls remain inside the scrolled page at its minimum size.
- Settings Value-column selectors use a bounded request width and a flexible grid column, so long camera, layout, and ShuttleXpress option lists do not push controls beyond the page edge.
- Settings Value fields now use a compact fixed lane with smaller default Entry/Spinbox/Combobox requests. Settings and Competition Wizard dropdowns retain the themed colours but use normal rectangular native list and field rendering.
- Camera startup now presents a translated “Looking for input from all sources” overlay with a 10-second progress bar. A background probe checks camera indices 0 and 1 without blocking Tk; if no frame arrives, the progress overlay is replaced by Try again and Help with camera actions. Retry stops and restarts capture asynchronously, starts its fresh 10-second window only after restart, cancels stale probes, and still shows recovery actions even when an earlier capture attempt had already incremented the lifetime frame counter.

## Lifetime additional-computer purchases (2026-08-20)

- Active lifetime licences keep their original `licenses` row and may add computers through the authenticated portal. Subscription, inactive, and already-full licences never receive the purchase option.
- Lifetime licences start at 2 computers, cost 4,990 Kč, and can grow to 10 total computers. Marginal one-time prices are computer 3: 1,490 Kč; computer 4: 1,290 Kč; computers 5-10: 990 Kč each. The Worker calculates totals; the browser never supplies a price.
- `POST /api/portal/additional-computers` validates the portal session, customer ownership, active lifetime type, integer quantity, and remaining capacity. It creates an official Stripe-hosted Checkout Session using one server-generated CZK line item per marginal computer and metadata for customer, licence, quantity, product, and purchase type.
- Migration `licensing-api/migrations/0005_additional_computers.sql` adds a unique Stripe-session purchase ledger. Webhook fulfillment requires `payment_status=paid`, verifies the existing Stripe signature, conditionally updates `max_devices` to stay at or below 10, and records an auditable `additional_computers_purchased` event. Duplicate sessions/events are ignored and abandoned or failed payments do not change entitlements.
- Test coverage includes marginal totals, breakdown rendering inputs, TypeScript type checking, portal routing, and the existing licensing tests. A Stripe test-mode rehearsal remains required before production deployment; configure test secrets and webhook delivery separately and never commit their values.

## Account portal login fix (2026-08-20)

- The login page must load `account-state.js` before `account.js`. The shared account script destructures `window.LJR_ACCOUNT_STATE` during startup; omitting this dependency prevents the submit handler from registering and leaves the email form visually unchanged.

## Website light-theme material correction (2026-08-25)

- The Apple material tokens in `website/tomaspisar.cz/overrides.css` must have explicit light-theme values. Reusing the dark translucent `--apple-surface` values in light mode produces broad muddy-gray gradients across product, signal, fact, contact, download, FAQ, and cookie surfaces.
- Light mode uses ivory translucent surfaces, restrained teal-gray borders, and softer neutral shadows. Dark mode tokens, layout, typography, responsive rules, and the dark product screenshot remain unchanged.
- The header theme control shows its current localized preference: System, Light, or Dark. The explicit choice is mirrored to session storage immediately so same-tab page navigation cannot reset it; accepted preference cookies additionally retain it across browser sessions and use the `tomaspisar.cz` domain so the main site and account portal share the choice. Every page with the control applies the cookie-or-session preference in its head before body paint.
- The 2026-08-25 production deployment is main-site Worker version `f6f8a35b-6cf1-45d1-80c2-a8ed11e5b2a2` and account/API Worker version `87742899-4c14-41f6-98d5-8e9a3e8a2d36`. Cache-bypassed live CSS/JavaScript matched the local assets, `/login` contained the early theme bootstrap with the required account-state dependency order, and `/health` returned HTTP 200.

## Activation feedback and device deletion state (2026-08-23)

- The portal distinguishes an inactive licence from an actually deactivated device. A stored active device on an inactive licence is labelled `Inactive licence` and must be deactivated before Delete is offered; only rows whose device status is `deactivated` may be deleted.
- Email-code and reusable-key activation run blocking network work on daemon threads while Tk polls results on its own event loop. Their theme-aware `Modal.Horizontal.TProgressbar` indicators are 10px high and animate for the full `Working…` request; duplicate actions are disabled, and controls recover after an error.
- Every `[data-installer-url]` button creates and opens the same focused browser/SmartScreen safety dialog immediately after the installer download begins, including `/welcome/`, `/download/`, and `/download/ljr/`. Closing the dialog restores focus to the button that started that download. The purchase-confirmation page also keeps the guidance visible beside its original button and uses a consistent plural company voice in English and Czech.

## Recording modes and operator timeline (2026-09-06)

- LongJumpReplay now supports a restart-applied `buffer` or `capture` recording mode. Buffer mode preserves rolling replay and Freeze; Capture mode disables ring-buffer persistence and saves only explicit Record/Stop sessions through the existing attempt/export pipeline.
- Capture mode records the current competition assignment, auto-stops at the configurable maximum (default 10 minutes), finalizes safely on shutdown, and adds Record/Stop markers to the saved attempt timeline. Capture packets retain monotonic media time plus a wall-clock timestamp for local `HH:MM:SS.mmm` display.
- The timeline has direct drag zoom, a visible span label, and local wall-clock playhead/tick labels. Applying Settings leaves an already-visible timeline sash untouched and only positions it when the timeline is newly shown. The current zoom limits are defined by the newer timeline evidence-layer section below.
- ShuttleXpress defaults are Live, Record/Stop, unused, latest Capture, and hold-to-play from the current position; button mappings remain configurable. Compact operator styling reduces control/panel density so the camera remains dominant.

## Timeline evidence layers and Settings information architecture (2026-09-07)

- The timeline zoom is logarithmic from exactly 1 second to 60 minutes and defaults to 60 seconds. Legacy zoom bounds are migrated by clamping them into this supported range. Drag changes stay in memory while moving and persist only when the drag ends; wheel changes use a short settling debounce.
- Recorded media is a labelled blue band with wall-clock start/end boundaries. Take-off Assist shows its actual analysed interval in violet, and its predicted frame uses an amber diamond/line plus a fixed ±100 ms confidence zone whose fill strength follows the confidence value. Manual markers, Freeze, and the fixed-centre playhead retain different shapes or line treatments so colour is not the only cue. The compact overview mirrors recorded, analysed, and predicted ranges without creating canvas items per refresh.
- Take-off Assist attempt persistence includes the first and last timestamps actually analysed. Older attempt JSON remains compatible because both fields are optional.
- Settings has eight task-oriented pages: General; Camera & recording; Competition; Judging & evidence; Board & Take-off Assist; Workspace & controls; Licence & support; and Advanced. General opens first. Existing configuration keys remain available, while low-level camera, codec, and performance controls live under Advanced.
- Settings search matches English and Czech labels, descriptions, page names, option values, and explicit keywords. It shows the results area before building missing sections in Tk batches. Apply reads constructed controls and retains saved values from unopened pages. Camera enumeration runs off the Tk thread on first use of the camera page.
- `Ctrl+F` focuses search. Arrow keys navigate results, Enter reveals and briefly outlines a setting, and Escape clears the query. Searching never marks the configuration as changed.
- Shared styled text and custom canvas/overlay text retain the compact-interface baseline. Settings keeps its fixed footer and existing window size; the Czech Browse control uses the same existing compact text treatment so it remains inside the minimum window.
- A failed Take-off Assist now raises a persistent `! Take-off Assist failed` warning beside the Freeze/Live controls for the active frozen attempt. Missing frames, no detected peak, analysis errors, and below-threshold confidence all use this failure path; returning Live, selecting another attempt, or receiving a valid candidate clears it.
- Capture-quality warnings no longer insert a banner above the workspace. The status row carries a compact warning such as `! LOW FPS 80/120 | DROPS 3`, preserving the camera's vertical workspace while keeping the operator signal visible.

## Corrected overhead and board projection (2026-09-08)

- Board projection and overhead rendering now use the foul-line orientation to map the physical 120.1 cm axis horizontally, so reversed/rotated corner orders do not transpose the board or move the fitted sole away from the source shoe.
- Optional camera profiles (including radial distortion coefficients) are applied before rectification. The Advanced camera wizard remains optional; the normal four-corner board workflow is unchanged.
- The review window asks for Board projection or Overhead shoe before analysing frames, keeps one truthful modeless determinate progress bar, and suppresses candidate thumbnails that do not contain a sufficiently confident shoe estimate.
- The frozen-attempt action is now **3D projection**. It first shows a modal determinate loader while a bounded shortlist is decoded, then opens a dedicated left-thumbnail/right-preview frame-selection page.
- Confirming a frame starts a second cancellable automatic-analysis loader. Board edges, the foul line, and a smooth sole/contact outline are detected before the projection workspace opens; unreliable analysis returns to frame selection without inventing geometry.
- The workspace shows the annotated original frame above two equal blank panels. Board projection and Overhead shoe each start only from their own Compute button and share one truthful modeless determinate progress surface. Back cancels stale work and returns to the cached frame selection.
- The former Set up board, Find board edges, Estimate foot, initial view-choice, and view-switch buttons are not part of the active 3D projection window. Automatic overlays remain editable; geometry changes invalidate both results and restore both Compute buttons.
- Clicking an Edit board, Edit foul line, or Edit shoe control enters precision mode: the annotated source frame expands to the available workspace and the projection panes temporarily hide. The same control exits precision mode and restores both panels; the optional Mouse zoom checkbox enables the cursor magnifier while editing.
- Take-off Assist combines shadow suppression, compact dark-object presence, and onset selection so it favours the first usable foot frame instead of a late trailing motion peak.
- 3D projection startup reuses the bounded frames that already passed Take-off Assist's compact-shoe gate (or the same five-frame temporal window if the assist is still finishing). It no longer decodes separate background references or reruns ranking and multi-frame shoe segmentation before opening the chooser; frame confirmation still performs the authoritative board, foul-line, and contact-outline analysis.
- Projection compute workers now report unexpected failures back to the Tk worker queue, so one failed board or overhead fit cannot leave the other Compute button permanently blocked. Empty rectification results fall back to a visible board crop instead of presenting an all-black panel.
- The workspace toolbar is grouped into navigation, editing, and calibration labels with larger controls. Editing hides the other actions and exposes Done plus the optional mouse zoom; the zoomed editing crop includes the board, foul-line, and shoe overlays.
- Frame confirmation uses two hidden temporal anchors outside the five visible candidates, applies physical shoe-size scoring while choosing contours, and retries against individual clean references when a median background is contaminated by the athlete. A remaining size mismatch opens the correction workspace with a clear warning instead of blocking the operator before Edit shoe is available.
- Projection results normalize OpenCV arrays before passing them to Pillow/Tk, and the worker-queue poller now survives display exceptions so a failed first view cannot prevent the other Compute action. Rectification also checks how much of the warped board maps to real source pixels and falls back to the visible calibrated crop when the homography would produce a mostly black board.
- Mouse zoom is available throughout the projection workspace, not only while a point-editing tool is active. Its checkbox clears the lens immediately when switched off, changes the source cursor, and reports the current on/off state.
- If automatic board, foul-line, or shoe-outline analysis fails after frame confirmation, the frame chooser preserves any geometry already found and shows **Set up manually**. The recovery workspace supplies editable board/foul handles, focuses the failed layer, accepts the first three points of a completely manual shoe outline, and asks the operator to re-analyse after correcting the failed geometry; provisional guesses are not persisted until edited.
- Projection canvases use Tk-native Windows cursor names (`hand2` for clickable results and `crosshair` in fullscreen); CSS cursor names such as `zoom-in` raise a Tcl error on Windows and must not be used.
- Shoe extraction supplements shadow-suppressed motion with non-shadow Lab colour/lightness change, joins nearby sole fragments, and strongly prefers physically typical shoe dimensions instead of treating every contour inside the broad plausible range equally. This prevents small heel or board fragments from outranking a complete sole.
- The projection workspace has a **Show outlines** switch. It removes board, foul-line, sole, and estimated-upper geometry from the source and both computed views while retaining the source imagery and measurement text; the active layer remains visible during editing. Mouse magnification remains rendered and follows the dragged point throughout a drag.
- Overhead reconstruction no longer rejects a selected outline because its apparent calibrated length or width falls outside a fixed shoe-size range. The local contour is scale-normalised only for fitting, while its original signed position relative to the foul line remains the classification evidence; camera distance and non-standard board size therefore do not block rendering.
- Active board and overhead projection images present **VALID**, **FOUL**, or **ON THE LINE** instead of centimetre clearance. Fullscreen uses the same classification. This is visual decision support and does not write the official Valid/Foul adjudication automatically.
- Automatic-analysis recovery is named for the failed layer. In particular, a foul-line failure returns to frame selection with **Set foul line manually**; it opens the selected frame in precision mode with two visible red endpoints and explicit instructions to place both endpoints, finish editing, and re-analyse.

### Unified top-down projection (2026-09-09)

- The projection action now uses the exact frame currently displayed in replay. Take-off Assist is not allowed to replace the operator's frame; up to three neighbouring frames on either side are hidden segmentation references only.
- The frame chooser and separate Board projection/Overhead shoe compute workflow are no longer active. The window opens directly into one Top-down projection workspace and starts one automatic background computation after analysis.
- Shoe extraction compares against every temporal reference, joins separated shoe regions, refines with bounded GrabCut, preserves concave contours, suppresses shadows, and treats calibrated dimensions only as geometry—not as a plausibility gate.
- Manual analysis failure stays on the current frame and opens the failed board, foul-line, or shoe editor directly. Completing an edit invalidates stale output and automatically recomputes the unified projection.
- Reconstruction results now carry observed, estimated, and contact masks plus a confidence-aware verdict. Low-confidence contact is labelled **REVIEW ORIGINAL**; only credible contact geometry drives the advisory classification.
- The unified result remains a flat board-plane view. The original frame remains authoritative and reconstructed regions are explanatory only.

### Board, shoe, and result refinement (2026-09-10)

- Automatic board calibration combines adaptive light-colour segmentation with rectangularity, opposing-edge geometry, red-tartan context, local brightness contrast, and optional dark-strip evidence. Analysis is bounded to a 1100-pixel working image and remains compatible with neutral indoor fixtures and partially visible boards.
- Foul-line selection scores both dark-strip coverage and transverse gradient support in the rectified board instead of selecting a Canny response alone.
- Shoe candidates are generated only inside the board-anchored search region. Selection uses each contour's nearest point to the foul line and board, relative completeness, connected shape, edge support, shadow content, and penalties for tartan, straight board markings, and exposed skin. Toe contours use a finer approximation than the former outline.
- Detection logs include board, foul-line, and shoe timing plus shoe candidate count and confidence. A lightweight Detection debug switch shows the board, foul area, shoe ROI, candidate contours, selected contour, longitudinal axis, heel, and toe without re-running analysis.
- The top-down raster keeps rectified observed pixels unchanged. Only the model-only area receives a blurred, low-opacity colour approximation with a dashed outline, and the contact mask is derived from the observed outline rather than the completed model.
- The fullscreen comparison reveals the completed projection with a 220 ms opacity transition followed by a 160 ms result-text transition. Both run through Tk's event loop without delaying computation, respect Windows client-area animation settings, and are cancelled when the review closes.
- If automatic shoe detection produces no trustworthy outline, the calibrated board projection still computes from the detected board and foul line inside the existing full-screen split review. The fallback raster is cropped to the rectified board pixels with no embedded title/verdict labels or reserved formatting area; the split-review badge communicates **SHOE NOT DETECTED**. Exiting split review reuses that already-computed board image in the unified workspace panel instead of exposing an unusable overhead Compute action. A toolbar **Show split review** action reopens the comparison from the cached result without recomputation and remains disabled until a result exists. Overhead reconstruction remains disabled until a shoe outline is supplied, and the manual shoe-edit path is preserved. Board and foul-line failures retain their existing manual calibration recovery.
- Take-off Assist now requires a compact shoe-presence signal in the selected frame instead of allowing the smoothed disappearance-motion peak to select an empty frame. Its relative-size gate accepts close-up shoes occupying up to 24% of the board ROI, rejects thin markings, and uses colour contrast as well as darkness. Configured lead-frame offsets are clamped to frames that passed the visible-shoe gate, and the cached projection references remain the original visible frames.

### Operator workflow and performance maintenance (2026-09-11)

- The main header now has a fourth Camera selector beside File, View, and Help, separated by a small gap. It lists detected cameras and routes a selection through the normal restart-safe camera settings path.
- The calibration wizard remains the shared board and take-off-line reconstruction editor. Its preview state places Confirm calibration before Back to edit, and returning from frozen replay animates the timeline back toward live media.
- Top-down visualization mouse magnification defaults off for new windows. The Settings dialog renders its General page first and defers secondary page construction until the event loop is idle, reducing perceived open latency.
- Performance buttons are presented as task-oriented Smooth live, Balanced judging, Fast review, Evidence review, and Custom modes. These modes adjust presentation workload only; retained evidence quality remains explicit.
- Take-off Assist waits briefly for pinned packets before declaring failure, and its configured Quick Review remains the smooth candidate-review path. Physical ShuttleXpress validation still requires connected hardware; parser, debounce, mapping, and action-queue behavior are covered by tests.

### RelayLab swimming application (2026-09-10)

### Recording library and product boundaries (2026-09-12)

- The Python/Tkinter application remains the authoritative LongJumpReplay desktop product. `native/` is a separate preview implementation and must not be treated as a second production pipeline.
- Live capture continues through `CaptureEngine` and `TimeRingBuffer`; Capture Mode is retired. The supported workflow is buffer -> Freeze attempt -> background encode -> persistent export, so clearing temporary cache never removes an exported recording.
- `AttemptManager` writes durable session metadata atomically, stages persistent video under `recordings/.incomplete/`, recovers finished recordings on restart, and leaves temporary cache cleanup independent of the recording library. Incomplete persistent markers are removed during recovery without touching unrelated user files.
- The recordings panel is the existing operator surface: it has a metadata search field, saved/temporary media state, date/time, duration, thumbnail fallback, asynchronous cached thumbnails, Open/Export/Delete actions, and an Open recordings folder command. Thumbnails are generated by `RecordingThumbnailWorker`, never by the Tk event loop.
- Mutable paths are resolved through `src/portable_paths.py` and `AppDataPaths`: cache, recordings, exports/evidence, adjudication, and recording thumbnails. Existing configured absolute paths remain valid; the new default recordings directory is additive and does not migrate or delete old files.
- `ProfessionalTimeline` keeps its pooled fixed-playhead renderer and animated return-to-live transition. The default vertical pane is compact (208 px usable baseline, down from the former 220 px) while the existing sash remains resizable within the configured bounds.
- Performance profiles are real presentation/analysis workload controls. They do not silently reduce retained evidence quality. The explicit Older PC profile remains the only frame-dropping tradeoff.
- ShuttleXpress remains optional HID input routed through the shared action queue: jog steps frames, the spring-loaded shuttle selects attempts, and configurable button actions preserve keyboard/controller independence. Physical device behavior still needs testing on a connected Contour unit.
- The website login remains email OTP backed by `/api/portal/request-code` and `/api/portal/verify-code`; the centered LongJumpReplay login composition adds code resend, change-email, expired-code, loading, and success states without changing authentication architecture. The logged-in portal continues using the same account/licensing backend and responsive site tokens.
- LongJumpReplay and RelayLab are separated by product routes and modules inside the shared static website because the current deployment paths and worker routing are shared. Do not move them into independent repositories or change deployment roots without updating the site worker and release configuration together.
- Paid feature checks are capability-based through `authorization_permits()`. Existing grants without a feature list remain compatible; future grants can explicitly include `takeoff_assist` for Pro. Trial capabilities remain replay-only and do not reset after restart/reinstall on the same Windows machine when DPAPI state is available.
- The Performance tab reports capture, encoder, buffer, queue, failure, RAM, cache, disk, and UI-latency health using one-second session samples. A unified background task controller owns migration and other disk work, with cancel/retry status feedback; notification text includes a non-colour symbol so warnings remain understandable without colour.
- Existing legacy `recording_*.mp4`/`.avi` files are copied and verified into `exports/legacy-recordings/` before originals are moved to a timestamped migration backup. The direct `MF_NATIVE` camera option uses the native CaptureHost ring when packaged and falls back to OpenCV Media Foundation for safe development/runtime compatibility.
- Portal pairing is an additive activation option: the app creates a short-lived token, six-digit fallback code, and locally rendered QR link, the signed-in website approves a selected active licence, and the app receives the existing signed authorization. New QR links open the standalone `account.tomaspisar.cz/approve/pairing` page, which shows only the current computer request, technical summary, eligible licence selector, and Approve/Decline actions. The page preserves the token through the existing email OTP login, waits for the desktop result, and shows activated, declined, failed, or expired outcomes. Opening the page records `viewed_at` in migration `0009_device_pairing_viewed.sql`; the desktop poll uses that signal to remove the QR image while approval is pending. The dashboard's manual six-digit pairing remains available. The backend persists `activating`, `declined`, and `failed` outcomes in migration `0008_device_pairing_outcomes.sql` and safely recovers stale activation claims. Email OTP remains the primary authentication flow.

- The authoritative static-site checkout now includes RelayLab at `website/tomaspisar.cz/swimming/relaylab/`. Its simplified surface keeps only the Team builder and Recommended lineup: name autocomplete, exact Czech Swimming ID/profile URL lookup, 4×25/4×50/4×100 relay settings, matching 25/50 m pool results, date filters, optional relay splits, and an exhaustive unique-swimmer lineup optimizer.
- The public Czech Swimming site rejects browser cross-origin requests, so `website/main-site-worker.ts` owns same-origin `GET /api/swimming/search` and `GET /api/swimming/swimmers/:id/times` routes. The proxy returns only RelayLab fields, validates IDs/query length, uses an eight-second upstream timeout, and applies edge caching while browser responses remain revalidatable.
- RelayLab uses a simplified light UI with restrained teal/coral accents, visible keyboard focus, 44px-class controls, responsive 375px-safe layout, and reduced-motion handling. `relaylab-core.js` is CommonJS-compatible for focused Node tests; `relaylab-core.test.cjs` covers exact filtering, relay split opt-in, unique assignments, ties, and manual completion in the core engine.
- The `/software/` catalog now lists RelayLab as `02 / WEB APP` beside LongJumpReplay, using the shared product-card layout and a link to `/swimming/relaylab/`.
- RelayLab uses one combined swimmer search field for names, exact swimmer numbers, and profile URLs. Clicking an added swimmer opens an accessible times dialog with the official Czech Swimming profile link.
- A small `Add unregistered swimmer` action opens a compact manual form for name plus four relay times. These swimmers are included in optimization and shown in the times dialog without an official-profile link.
- The distance control includes 4×25, 4×50, and 4×100. For 4×25, the 25 m pool is selected automatically and the 50 m pool option is disabled because a 25 m leg cannot be swum in a 50 m pool.
## 2026-09-13 startup splash lifecycle and visual refresh

- The Tk startup window in `app.py` must never call `root.update()` from a
  progress event after `MainWindow` has started recurring camera/UI callbacks.
  A nested update loop can continuously consume those callbacks and prevent
  `StartupWindow.destroy()` from running, leaving the topmost splash over the
  fully loaded application. Startup progress events now flush idle drawing
  only; the main window is painted, the splash is destroyed, and then the
  normal `mainloop()` begins.
- The splash uses compact custom dark rounded progress tracks and a rounded
  action style for startup failures. The Details disclosure and its persisted
  preference were removed; progress events still update only the visible
  current-stage status and real overall/current-stage values.
- Its rare startup entrance uses a visible 280 ms opacity-only strong ease-out
  fade (120 ms when Windows' client-area animation preference requests reduced
  motion); progress and layout never animate with it.
- The splash and PyInstaller bootloader continue using the existing athlete
  artwork in `assets/long_jump_splash.png`; the website's separate take-off-board
  hero remains website-only.
- Shared `themed_message()` dialogs now show semantic circular symbols for
  information, warnings, errors, and confirmation questions. Legacy info calls
  infer warning/error symbols from their title/message, while new call sites can
  use explicit warning/error helpers.

## 2026-09-13 website not-found fallback

- The static site includes a responsive bilingual `404.html` that uses the
  existing header, typography, colours, language switch, footer, and catalog
  actions. `website/wrangler.jsonc` sets Workers Assets to `404-page` handling
  so unknown public paths render this page rather than a generic response.

- Automatic take-off live gating samples the reduced board ROI at up to the UI refresh cadence, measures proximity from the nearest moving contour edge (not its centroid), and exposes `AUTO STARTING`, `AUTO READY`, `AUTO DETECTING`, calibration, and entitlement states on the live overlay. The full advisory remains conservative and never changes the official judge verdict.

- Automatic triggering anchors detailed analysis to the first near-line activity rather than the later motion peak, because the latter is commonly the shoe leaving or a following shadow. Takeoff Assist requires current-frame appearance evidence, and failed automatic analysis falls back to the trigger timestamp instead of frame zero.
- Takeoff Assist accepts a shoe entering through the top edge of a camera-cropped ROI with reduced confidence, while continuing to reject side/bottom-clipped contours; automatic analysis uses only a short post-trigger window to avoid selecting the following shadow.

- Top-down Projection receives the persisted automatic advisory for its attempt and uses the same localized verdict, confidence, and semantic colour as Auto/Takeoff Assist; its own projection measurement remains the fallback only when no automatic advisory exists. Automatic advisory borders on the main video are 8 px and persist until the operator returns to Live.
## 2026-09-15 competition identity and roster setup

- `CompetitionConfig` persists `competition_name` and ISO `competition_date`. The Competition Wizard defaults a new event to today's local date and a date-based long-jump name, validates both fields for competition modes, and keeps Judge-only Replay backward compatible.
- The wizard preloads the durable adjudication roster, preserves existing entries even when an older saved count is stale, and exposes the existing native Tk roster editor directly from each Boys/Girls group card. Operators can add, edit, remove, and reorder athletes with localized name, club, and bib fields before starting.
- The identity page can optionally query the public online.atletika.cz calendar for the selected date (today by default), then load published long-jump categories and their athlete names/clubs in a background thread. The operator chooses the event and categories; unavailable internet, absent start lists, or upstream markup failures leave manual entry untouched.
- Starting a competition commits the enabled groups' roster through `AdjudicationSessionStore.replace_roster` and then applies the competition configuration. The old two-argument wizard completion callback remains supported for isolated/tests callers.
- The existing competition banner includes the saved competition name; session manifests already serialize the new fields and roster without a parallel metadata store.

## 2026-09-17 announcer helper

- A compact, persisted Announcer Helper below the right-side notebook names the current athlete and the next pending athlete in English or Czech. It is enabled by default, can be hidden from View, and disappears outside competition mode.
- The helper follows the existing round-major competition order, attempt overrides, finals, manually selected cells, and skipped cells without mutating rotation. Freeze preserves the athlete who just jumped until return to Live; opening historical recordings does not replace the live announcement target.
- Announcer names use uppercase surnames with a localized numbered-athlete fallback. The final athlete and completed-competition states have explicit localized messages.

## LongJumpReplay purchase dialog (2026-10-14)

- The public product buy cards open an accessible native dialog for the selected plan. It uses shared site typography, surface and button tokens, a 220 ms entrance, reduced-motion support, focus restoration, mobile scrolling and Czech/English agreement copy. All three existing consent controls remain required and unchecked; there is no email field or second plan selector.
- `/api/longjumpreplay/checkout` accepts an omitted email, keeps versioned consent evidence and price allowlisting, and opens hosted Stripe Checkout to collect it. The signed payment webhook validates and saves the Checkout email before fulfilment/confirmation. No D1 migration is needed: pending orders use an empty email until payment. Subscription metadata uses `subscription_data`; one-time payments use `payment_intent_data`.
- The duplicate account checkout assets are removed. Legacy `/checkout` URLs redirect to the public `#buy` section, which is also the Stripe cancellation destination. Deploy both the licensing production Worker and the public-site Worker for this change.
- Validation: 89 website tests, 68 Worker tests (with a 20-second timeout for the slower account isolation test), TypeScript and JavaScript checks pass. Local browser preview verified 390px scrolling, bilingual copy, required unchecked agreements, failure recovery and keyboard dismissal. Production browser checks verified both selected plans, no email input and restored focus. No live purchase or payment was submitted.
- Deployed licensing Worker `82187b23-4063-4c0d-8f2a-f34351f137f7` and public site `80d4c5df-198b-4bea-a01b-28411901bb83`. The legacy checkout returns 302 to `#buy`; cache-busted JavaScript and CSS return HTTP 200 with the correct content types. Unresolved server tax placeholders are kept out of customer-facing modal copy; no tax treatment is invented.
