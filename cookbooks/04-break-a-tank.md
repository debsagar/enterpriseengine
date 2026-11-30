# Break a tank

A heated mixing tank loses steam at minute 60. How long until the temperature alarm?

```python
from components.sim import PlantInputs, initial_state, step_until_event

N = 120 * 6  # two hours; six 10-second scans a minute


def steady(value):
    return [value] * N


inputs = PlantInputs(
    Ff=steady(15.0), Tf=steady(25.0), Ta=steady(20.0),  # feed m3/h, feed C, air C
    Ph=[6.0] * 360 + [-0.75] * 360,  # steam pressure in bar above air, lost at minute 60
    spT=steady(78.0), spL=steady(2.0),  # targets: 78 C, 2 m deep
    mT=steady(1), mF=steady(2), mL=steady(1),  # heat, steam and level control modes
    nT=steady(0.0), nF=steady(0.0), nL=steady(0.0),  # sensor errors
)
state, samples, event = step_until_event(initial_state(inputs), inputs, N, {"pvT": 65.0})
print(f"{event['kind']} at minute {event['k'] / 6:.1f}")
```

```text
alarm at minute 71.0
```

Change `Ph` back to `steady(6.0)` and there is no alarm. The state is plain data, so you can save it, or step both versions from the same moment and compare them.
