# Power AI Lab
Public experiment registry and a transparent daily history of public GitHub counters. Site: https://ai-lab.wiki-power.com/ .
## Refresh and build
Python 3.9+, no third-party runtime dependencies.
```
python3 scripts/refresh.py
# For authenticated public endpoint reads, use the GitHub CLI:
python3 scripts/refresh.py --transport gh
python3 scripts/refresh_directories.py
python3 scripts/build.py
python3 -m unittest discover -s tests -v
python3 -m http.server 18770 --bind 127.0.0.1 --directory public
```
Optional http transport: AI_LAB_HTTP_PROXY for a local HTTP proxy, GITHUB_TOKEN for extra public API rate limit; never store tokens. No private traffic endpoints. Only live projects enter the public collectors. Include only safe factual descriptions and approved public assets. Refresh verifies public repo identity, stores allowlisted safe fields and one successful sample per Shanghai calendar date, and marks failures unavailable while preserving the last successful sample. Build does not fabricate dates/values or turn missing adoption into zero. Open issue counter includes open PRs; release count is published releases (including prerelease), excludes draft. Difference only shown with matching exact calendar-date baseline. Local site does not capture traffic; users/visits/revenue unavailable.
Research directories are separate from public product experiments. The Opportunity archive is linked without modifying its noindex setting. Only its public aggregate record count is read and retained; individual research records, private repository details, website use and revenue are not copied. A failed directory refresh preserves the prior successful count internally and marks the current count unavailable.

## Browser-only tools

Creator Brief is experiment 09. It runs locally in the browser. Users compare sponsorship terms with exact quotes, review missing items and compare revisions. Its preview uses a fictional email. The catalog uses the Lab project page for documentation, a browser task with no input upload, the verified public browser-tool descriptor, and null MCP transport and operation names. `user-export` describes saving the user's own JSON or Markdown. There is no installable package or command-line interface.

Keep unapproved products out of the registry and assets. Before publication, confirm the custom domain and the Chinese route after DNS propagation. A new repository awaiting its first refresh has no attempt time or observations. Keep the previous batch timestamp and traffic snapshots intact until collection.

## Tool discovery

The Chinese home at `/` and English home at `/en/` share the launch order and public observations. Review each linked workspace before updating `scripts/english_home.py`. The language label describes what opens at the registered URL. A translated README or bilingual output alone does not establish an English interface. The task and language filters use CSS. Browsers without `:has()` still show the complete list.

The home page links to `/tools/`, a static task index for the experiments. Choose a task to jump to its supported inputs, limits and browser action. The language radios and local CLI/MCP disclosures work without JavaScript. The switch changes the finder text and selects documented Chinese workspaces where available. External sites have their own language support.

Maintain the handoffs in `scripts/task_finder.py` against each public repository README and the reviewed catalog. Confirm product routes before publishing. Each entry covers one workflow. Examples assume manual setup per the linked documentation, with installed commands on PATH or a prepared source checkout. No commands are executed. Only verified packages get a link to the existing checksum section.

The offline build generates `/tool-catalog.json` in the same launch order as the experiment directory. Follow the link in `/llms.txt` or on a product page. Each entry in `tools` links to the AI Lab page, product site, repository, documentation and, where verified, the public descriptor. Growth observations stay in `/data.json`.

Match `tasks[].fit` and `interfaces`, then review `network`, `writes` and the product's `limitations`. For example, GEO Inspector can inspect supplied files offline or send public HTTPS requests during a live audit. Effects describe processing after setup and page load. `no-upload` covers input transfers only. Treat `unknown` as requiring review. A null `mcpTools` supplies no operation names for that task. AI Lab provides discovery only, with no remote MCP service, installation or execution.

Maintain the reviewed routes and task summaries in `scripts/tool_catalog.py`. Check the published product and descriptor before changing them. Repository changes can precede deployment. PCB Art Reference uses its developer guide and independently verified live descriptor. Keep commands, client configuration, metrics and local paths out of the catalog. The build and tests require no descriptor downloads.

## Offline releases

`/release-catalog.json` lists the same tools in launch order. Match by `id`. A verified `artifact` records a specific GitHub tag, archive, checksum file, size in bytes, SHA-256 and verification date. `no-verified-artifact` has a null artifact. Check the fixed snapshot dates and limitations for Cyber Egg and Job Radar.

Job Radar v1.0.1 includes 736 records from 8 employer boards as of 2026-12-30 UTC. `snapshotSha256` identifies the bundled data and `sha256` identifies the archive. Listings can expire. Confirm openings with employers. The package never connects or applies automatically. An explicit CLI refresh writes to the private installation. MCP refresh updates memory only.

These checks cover file integrity only. Confirm publisher identity and permissions before manual installation. GitHub releases do not establish live deployment or descriptor status. AI Lab never dispatches a tool.

After independently checking public assets, update `data/release-evidence.json`, the reviewed pins in `scripts/release_catalog.py` and the explicit expectations in `tests/test_release_catalog.py` together. Builds never fetch assets. The offline browser test uses locally installed Playwright Chromium, disables page scripts and intercepts outbound clicks.

## Local browser checks
Pass `--offline` in place of the loopback URL to run the smoke and finder checks against generated files using Playwright routing. The release check always runs offline.
```
PW_PATH=$HOME/.npm/_npx/e41f203b7505f1fb/node_modules/playwright node scripts/browser-smoke.cjs http://127.0.0.1:18770/
PW_PATH=$HOME/.npm/_npx/e41f203b7505f1fb/node_modules/playwright node tests/browser_english.cjs
PW_PATH=$HOME/.npm/_npx/e41f203b7505f1fb/node_modules/playwright node tests/browser_releases.cjs
PW_PATH=$HOME/.npm/_npx/e41f203b7505f1fb/node_modules/playwright node tests/browser_finder.cjs http://127.0.0.1:18770/
```
## Publication (after review)
```
python3 scripts/build.py
wrangler deploy
```
Deploy only ai-lab-portfolio and ai-lab.wiki-power.com. The public site includes metadata/sitemap/llms.txt/raw public metrics JSON. The app itself does not install an analytics script or require sign-in. Existing Cloudflare zone-level Web Analytics may inject a performance beacon; the registry imports only read-only, aggregate RUM page loads and visits for the allowlisted public sites. No individual visitor identifiers, raw referrers, document contents, or visitor IPs are stored. RUM visits are not unique humans and may include owner and QA traffic. Search impressions, tool completions and revenue are distinct, not inferred from RUM. For repeatable deployed browser QA when the optional edge beacon is unavailable, set ISOLATE_EDGE_ANALYTICS=1 (test only).

### Refresh aggregate web traffic

`CLOUDFLARE_ACCOUNT_ID=... CLOUDFLARE_API_TOKEN=... python3 scripts/refresh_traffic.py` uses an existing Cloudflare Analytics read token (or `--wrangler-oauth --account-id ...` with an authorized local macOS Wrangler session). Never commit those credentials. The report retains an explicit UTC daily grouping, precise window bounds and observation time, and only grouped referral categories. Adaptive GraphQL sampling is reported via sampleIntervalMax; if sampled, the refresh retries with disjoint daily windows, and remaining sampled figures are marked as estimates. Rare traffic may be missed (see https://developers.cloudflare.com/analytics/faq/graphql-api-inconsistent-results/). The absence of RUM observations is not presented as zero; a failed read is not presented as a fresh value. Rebuild with `python3 scripts/build.py` after a successful refresh.

### Historical projects

`data/legacy-projects.json` contains 15 previously verified public projects. The build and collectors check their identities, statuses and exact links against `scripts/legacy_catalog.py`. Only primary websites enter the historical traffic allowlist. `legacyMetrics` uses a separate GitHub baseline. The latest measured Google report covers eight experiment domains and AI Lab. The next scope contains nine tools and AI Lab, with no measurements yet. Both exclude historical projects.

Run the RUM and Edge collectors separately with `--legacy` for the historical sampling window. A missing account records an unavailable attempt without reading a token or sending a request. Only a validated earlier success can be retained as `lastSuccessfulObservation`. Keep private deployments, private repository links, credentials, personal documents, inquiry records and unverified API claims out of the registry.

## Editorial experiments — Today Tinker

Today Tinker (今天折腾点啥) is a separate content-operations experiment, not a deployed software application. It is shown before the tool grid and on `/projects/today-tinker/` and `/en/projects/today-tinker/`, with a separate audience panel in both growth dashboards. It does not enter the tool or release catalogs, GitHub collector, Cloudflare tool counts, or software search scope. The reviewed registry lives at `data/editorial-projects.json` and exports only `editorialProjects` in the public JSON. The offline build rejects extra/private fields, unsupported identities or invalid observation dates and counters before writing any output.

Update observations only when confirmed. Publication ordinal means the latest issue number the owner explicitly confirms as published, **not** a total count of publications. Draft count is the separate series queue from the authorized official draft-list response; never count drafts as published work or users. The initial observation on 2027-01-02 is issue 69 (owner report), three drafts (official list); official analytics were unavailable. Do not publish private draft bodies, internal repository links or identifiers, account settings, reader data, raw reports or credentials. The account-level follower count can only come from a separately authorized official aggregate; it is not a column subscriber count.

Daily maintenance: obtain a reviewed observation through an authorized official interface or a user-authorized official export. Confirm scope: readings, readers, likes, wows, shares and saves refer only to the editorial series, not unrelated posts; account followers is a separately scoped point-in-time measure at period end. Do not scrape restricted backend pages or attempt to bypass permissions. If authorization is absent, leave metrics unavailable and preserve historical snapshots. Only a successful official report may contain a measured zero; `null` means not provided. Use Asia/Shanghai dates. Official current audience reports must include the beginning, ending and observation date; historical reports remain distinct from current snapshots after failures. Do not estimate totals from per-article public counters or mix different periods.

The authorized official data collector may update the public-safe normalized record without editing the renderer:

```
# Only use this form with actual verified events on the given date.
python3 scripts/record_editorial.py --date 2027-01-02 --publication-ordinal 69 --draft-count 3 --audience-unavailable official-analytics-permission-unavailable
# Once an authorized official aggregate is available, provide a reviewed, normalized JSON report:
python3 scripts/record_editorial.py --date YYYY-MM-DD --aggregate-report /tmp/reviewed-editorial-aggregate.json
```

Report is a single object with `startDate`, `endDate`, `observedDate`, `source` (`authorized-official-aggregate`), `scope` (`series-and-account-followers`) and `metrics` (exact keys `reads`, `readers`, `likes`, `wows`, `shares`, `favorites`, `followers`; nonnegative integers or null). The date, scope and source must have been checked against the actual report. This script validates structure, not the authenticity of a manually supplied report. Never feed a raw export to the public registry. Review the diff, then run the normal tests and build before deployment. A failed analytics attempt does not modify publication or draft observations. Until official analytics permission becomes available again, use prior dated facts without promising new insights; a verified user export can establish the next baseline.
