# Scripts

Run these utilities from the repository root.

| Script | Purpose |
| --- | --- |
| [`check_data.py`](check_data.py) | Verify bundled hashes, record counts, and selected links offline. |
| [`check_versions.py`](check_versions.py) | Check workspace package versions and changelogs. |
| [`check_imports.py`](check_imports.py) | Check package import boundaries. |
| [`check_release.sh`](check_release.sh) | Build wheels from committed source, exercise the installed APIs, and verify checkpoint compatibility rules. The gate fetches the previous release source. |
| [`build_viewer.py`](build_viewer.py) | Rebuild the [data viewer](../docs/data-viewer.html) from the bundled exports. |
| [`generate.py`](generate.py) | Entry point for the native Norvale generator. |
| [`simulate.py`](simulate.py) | Entry point for running a versioned Norvale scenario. |

For an offline check of the shipped dataset, run `python3 scripts/check_data.py`. For generation and simulation prerequisites, see [Generating](../docs/GENERATING.md) and [Norvale](../docs/NORVALE.md).
