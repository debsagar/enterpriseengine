# EnterpriseEngine handoff · 28 December 2026

**Current question:** Can an agent recover how a company works from the records its employees see? Norvale is the first company. Engine owns the simulator and the reference definitions. [EnterpriseHarness](https://github.com/debsagar/enterpriseharness) owns extraction and decision support. Hillclimb is parked.

## First ten minutes

1. Read [SPEC](../SPEC.md) and [DECISIONS](../DECISIONS.md). Follow the [A–L operating loop](ARCHITECTURE.md) when changing runtime behavior. The [history](HISTORY.md) explains the choices.
2. Read the [ontology instructions](../ontology/README.md). Start with Purchase Receipt Line → Purchase Order Line. Its key identifies a particular ordered line even when a supplier sells the same item on several orders.
3. Follow [scenario validation](../packages/environments/src/environments/norvale/simulate.py), [company provisioning](../packages/environments/src/environments/norvale/integrations/company_run/provision.sh), [initialization](../packages/environments/src/environments/norvale/native/company.py) and [catalog assembly](../packages/environments/src/environments/norvale/native/recurring_extensions.py). The [generic registry](../packages/components/src/components/registry/__init__.py) alone does not launch this company.
4. For a code change, work on a branch from current dev. Run the [offline checks](../README.md) and record the exact inputs and checks. No services are required for a documentation review.

## Scope for the next task

Bind the Maker model to existing behavior and compare the resulting configuration with the original before considering a rerun. The current reference was authored retrospectively from source. It did not generate the historical data. Keep scheduling, stochastic behavior, initial values and application implementations separate from type definitions.

For recovery, give Harness only approved observable exports. Keep reference files, simulator code, private traces, scoring keys and historical answers outside the agent workspace. Compare answers to questions about meaning before introducing particular orders, future events or planning. Record expert help separately.

## Evidence boundaries

- [Bundled data](PROVENANCE.md) covers the earlier completed 120-day run. Its limitations include nominal QA and no observed standing-policy execution.
- The later local run at c0fe189 stopped on business day 73 of 180. It has 73 manifests. The source archive and saved configuration make retrospective inspection possible. Leave the run frozen.
- Forking requires a snapshot of every attached system. Live Norvale connectors do not support that operation. Offline tests demonstrate branching with supported components.
- The [historical demos](../demo/README.md) describe earlier milestones. The separate Harness now exists. No active job is required to resume this work.
