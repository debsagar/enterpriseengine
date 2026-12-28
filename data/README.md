# Frozen Norvale baseline

This directory contains the published 120-day Norvale trajectory ending April 30, 2027.

| File or directory | Contents |
| --- | --- |
| [`summary.json`](summary.json) | Run totals and reported model usage |
| [`manifest.json`](manifest.json) | Export metadata and SHA-256 digests |
| [`checks.json`](checks.json) | Results saved by the original live-run checks |
| [`observable/`](observable/) | Filtered native business records, tickets, and mail |

Treat all frozen evidence as immutable. Preserve published files and hashes, and put any changed behavior in a separate run. The filtered exports support record inspection. See [Provenance](../docs/PROVENANCE.md) for scope and limitations.

Verify the manifest hashes, counts, and selected record links from the repository root.

```bash
python3 scripts/check_data.py
```
