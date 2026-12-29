# Design and release review

This public experiment registry uses an editorial visual system inspired by the [Sunbeam design system](https://design.astrafoundry.si/). Product previews are captured from the actual public products; Inkbook's preview shows a real synthetic sample conversion, not a physical device or a mock user. PCB Art Reference previews show the published original design catalogue and layer controls. The previews do not imply usage or fabrication results.

## Release verification (2026-12-29)
- Two rounds of GPT-6.3-Astra design implementation and independent screenshot review; critique informed the actual preview, CTA hierarchy, compact growth table, and clearer metric semantics.
- 16 unit tests and 16 actual browser page/viewport combinations at 1440, 768, 390, and 320 px; checked navigation, geometry, keyboard access, preview links, data and sitemap.
- Product links and public GitHub identities checked; Opportunity is a separate research directory, with only its record count used and original noindex preserved.
- The application collects no private repository information, visitor identity, uploaded files, traffic or revenue. Cloudflare zone-level optional RUM was observed separately; its statistics are not imported into this registry. Missing observations remain explicitly unavailable.
- Metrics are public GitHub counters, not external user counts. Historical changes require actual comparable date baselines.

See [README](README.md) for build and refresh instructions.
