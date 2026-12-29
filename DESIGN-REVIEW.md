# Design and release review

## Design baseline
Use the Sunbeam reference (https://design.astrafoundry.si/) as a foundation: warm ivory canvas, near-black ink, deliberate yellow primary action, fine borders, restrained surfaces. The archive should read as an independent experimental products journal rather than an enterprise metrics dashboard. Product imagery is cropped from the actual public product pages, not invented UI or adoption claims.

## Verified locally
- 2 publicly accessible product websites and public repository identities; public GitHub counters from a timestamped read. Opportunity is separately listed as a live research directory, with public aggregate archive size, and its noindex status preserved. It is not counted as a product or payment.
- 4 pre-rendered routes, static responsive markup, help/methodology, raw JSON, canonical metadata, structured data, sitemap, robots, llms.txt.
- Collector unit tests, local Chrome viewport/route smoke, manual visual examination of desktop/mobile and detail.
- No tracking, private repository information, traffic, user or revenue data is collected.
- Public data source failures must remain explicit; a failed read is not zero and the last successful point is not relabeled.

## Release gate
Before deploying, complete the requested independent visual design review using the requested Astra model when it becomes available; inspect all desktop/mobile views against the reference, revise if needed and rerun tests. Review the public file allowlist for personally sensitive data, exact domain routing and public repository visibility. Do not state that independent review has occurred until it actually has. No actual user-growth claim is supportable until credible adoption measurements exist.

Local screenshots (ignored by git) are generated in `screenshots/`, full page at 1440, 768, 390, 320 px. The local preview listens only on 127.0.0.1:18770.
