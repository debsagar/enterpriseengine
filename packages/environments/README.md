# Environments

An environment assembles company-specific configuration, component instances, starting state, and business rules. [Norvale](../../docs/NORVALE.md) models manufacturing from order intake through production. [Managed Services](../../docs/MANAGED-SERVICES-SLA.md) models a non-factory firm with contracts, support SLAs, and labor.

Select and validate the component manifest, then construct `Engine` with a company consumer and the appropriate transports. The engine dispatches work to the consumer's `handle(run, kind, payload)` method. The consumer applies business rules and uses the runtime for scoped evidence, scheduling, and confirmed writes. See the [Norvale consumer](src/environments/consumers/norvale.py) and [Managed Services consumer](src/environments/consumers/managed_services.py).

```mermaid
flowchart LR
    Manifest[Company component manifest] --> Preflight[Registry validation]
    Preflight --> Setup[Company setup]
    Setup --> Engine
    Engine -->|Dispatch events| Consumer[Company consumer]
    Consumer -->|Read evidence and confirm writes| Apps[Application transports]
```

Norvale uses ERPNext for business records, Gitea for tickets, and mail for correspondence. New-run configurations can add Odoo MES for shop-floor work, a separate QMS for quality records, and InvenTree PLM for product definitions. Matrix and Calendar are provisioning dependencies in the documented setup. The frozen release contains ERPNext, Gitea, and mail evidence. See the [generation guide](../../docs/GENERATING.md) and [release provenance](../../docs/PROVENANCE.md).
