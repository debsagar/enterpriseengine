# How the enterprise project evolved

This is a reading guide to the evidence through 28 December 2026. Numbers in parentheses refer to lines in the maintainers’ append-only enterprise PROJECT-LOG.jsonl, stored on the research machine under /data/enterpriseknowledge. The repository log stops in November. Software changes in the companion repository are identified by commit.

## October · from individual processes to company meaning

The October 16 question was how to reconstruct an enterprise from fragmented records. The first Norvale generator produced SAP-style tables, plant records and documents. Replaying the synthetic fixture gave 90,321 rows and 40 documents. A supplier change could be followed through purchasing, quality and production. Closed-book agents and role-scoped tools exposed gaps between what a company knows and what an employee can retrieve (1–12, 75).

On October 29 the owner proposed defining the company first and measuring what a harness could recover (83). A process catalogue supplied vocabulary but left record ownership, keys and handoffs unresolved. This is why the project kept the business applications in the loop.

## November · make records come from operations

The early employee simulation exposed a serious problem. A private ledger and ERP could disagree (158). Experiments with rules, agents and extraction led back to native software, permissions and readbacks (175–188). A fixed schedule also hid the consequences of decisions. The recurring company loop responded to state instead (244–251).

The [120-day release](PROVENANCE.md) recorded 258 orders, 328 production jobs, 70 routing calls and 105 model decisions (257). November integration work connected revisions, production, lot quality, partial completions and payment reconciliation across applications (269–270, 310, 352, 381). Engine took ownership of time and checkpoints while environments retained company behavior.

A separate November 26 metadata experiment used 84 verified questions across Norvale and BPI. The metadata-assisted arm answered 40 correctly and the raw schema arm 30. Both missed every one of 12 cross-system traces. This measured question answering over records. Its evidence is in the local ontology-bench project log.

## December · what the harness learned

The longer run used a different source release and configuration (403–406). The December 8 launch at c0fe189 stopped on day 73 with an oversized HTTP request. The audit also recorded finance permission errors, an overly permissive citation check and the live fork limitation (407–410). Preserve these as known limitations of the corresponding runs.

EnterpriseHarness progressed from benchmark-specific replay to a general world model (10308e3), versioned artifacts and tools (bef87b0), restored workspace access (de53ae4), temporal checks (d882a6b) and additive benchmark tools (02c4786). Its historical pilots yielded mixed decision results. The first Hillclimb pilot retained the baseline. None of these measured semantic recovery directly.

The December 24 review put semantic recovery first. The [Maker reference](../ontology/README.md) captures a slice of the company. The saved model contained matching fields for 16 of its 22 links. Two further parent associations came from the loader. Four supplier/customer associations were absent in that artifact. This was an informal inspection of an earlier workspace, without a false-positive audit. It is a starting observation, not a percentage of company knowledge recovered.

## What stays

Use the same engine and extraction harness. Separate company definitions, instances, changes over time and decisions. Test expert corrections on new questions. The long-term outcome is employee time saved at comparable quality. No productivity result has been established.
