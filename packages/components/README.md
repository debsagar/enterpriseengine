# Components

Component descriptors declare versioned types, typed configuration and saved state, events, parameters, dated policies, relations, and adapter requirements.

| Catalog entry | Purpose |
| --- | --- |
| [`norvale`](src/components/norvale.py) | Site, role, product, and customer types |
| [`factory`](src/components/factory.py) | Workstations, warehouses, suppliers, and manufacturing records |
| [`weekly_demand`](src/components/weekly_demand.py) | Weekly demand process declaration and behavior |
| [`process.tank`](src/components/sim.py) | Steam-heated tank with scan-based state and boundary events |

Before starting a run, use [`Registry.resolve(manifest)`](src/components/registry/__init__.py) to check version compatibility, typed instance values, policy intervals, target relation types, and the availability of required adapters.

```python
from components.catalog import manifest, registry

resolved = registry().resolve(manifest(instances, adapters=adapter_ids))
```

To add a component, follow an existing descriptor and give the type a versioned ID. Include it in the bundled [catalog](src/components/catalog.py), add an instance with the required values and links, and check that the registry accepts it and rejects invalid input. See the [component guide](../../docs/COMPONENTS.md) and [registry contracts](../../contracts/test_v1_registry.py).
