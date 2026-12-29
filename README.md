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
Optional http transport: AI_LAB_HTTP_PROXY for a local HTTP proxy, GITHUB_TOKEN for extra public API rate limit; never store tokens. No private traffic endpoints. Every project in data/projects.json is explicitly public and verified. Add projects only after public verification; include only safe factual descriptions and own public assets. Refresh verifies public repo identity, stores allowlisted safe fields and one successful sample per Shanghai calendar date, and marks failures unavailable while preserving the last successful sample. Build does not fabricate dates/values or turn missing adoption into zero. Open issue counter includes open PRs; release count is published releases (including prerelease), excludes draft. Difference only shown with matching exact calendar-date baseline. Local site does not capture traffic; users/visits/revenue unavailable.
Research directories are separate from public product experiments. The Opportunity archive is linked without modifying its noindex setting. Only its public aggregate record count is read and retained; individual research records, private repository details, website use and revenue are not copied. A failed directory refresh preserves the prior successful count internally and marks the current count unavailable.

## Local browser checks
```
PW_PATH=$HOME/.npm/_npx/e41f203b7505f1fb/node_modules/playwright node scripts/browser-smoke.cjs http://127.0.0.1:18770/
```
## Publication (after review)
```
python3 scripts/build.py
wrangler deploy
```
Deploy only ai-lab-portfolio and ai-lab.wiki-power.com. The public site includes metadata/sitemap/llms.txt/raw public metrics JSON. The app itself does not include analytics or sign-in. Cloudflare zone-level Web Analytics may inject a performance beacon independently; no such metrics are imported into the registry. For repeatable deployed browser QA when the optional edge beacon is unavailable, set ISOLATE_EDGE_ANALYTICS=1 (test only).
