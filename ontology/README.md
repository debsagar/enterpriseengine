# Norvale reference ontology

[Source](norvale.mjs) uses [Palantir OSDK Maker](https://github.com/palantir/osdk-ts/blob/main/packages/maker/README.md) pinned to 0.103.0. [audit.py](audit.py) checks field projections, link endpoints and source references, then generates an offline explorer from Maker metadata. No Foundry credentials are required.

From the repository root with Node/npm and the Engine Python environment installed:

```sh
uv sync --frozen
(cd ontology && npm ci --ignore-scripts && npm run build)
uv run --frozen python ontology/audit.py
```

Open `ontology/build/explorer.html`. The generated model is in `build/ontology.json`. The current slice has 15 object types, 72 properties and 22 link types. Two objects represent nested lines. The explorer lists the process record types outside this slice.

For an optional read-only check, pass the path to an observable Delta directory as the last argument to audit.py. The historical check at Delta version 2114 found examples of all 22 links with no missing target IDs across history. This checks key existence across versions. A release decision still depends on the correct inspection version and lot scope.

The Maker file is a retrospective research reference. Keep it on the evaluator side. No production write actions, live Foundry deployment or simulation loader are supplied here.
