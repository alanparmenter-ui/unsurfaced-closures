# Gone Laning data

Daily check of council traffic orders on byways and unsurfaced roads in England and Wales. The result is `closures/closures.json`, which the Gone Laning map reads.

- **It runs by itself.** New closures go live the same day. A lane reopens once its order has been missing from a healthy source for 14 days in a row.
- A "Closures to check" issue opens only when something needs a person: a source down for a week, or a change too big to trust. It closes itself when the fault clears.
- If a source fails or suddenly shrinks, the last good copy is kept and flagged.

This is not legal advice and it is not complete. Signs on the ground always win.

## Sources
Council traffic order lists, most of them collected by [LPSD-1/trailblazer-datasets](https://github.com/LPSD-1/trailblazer-datasets). Contains public sector information licensed under the Open Government Licence v3.0, and council data published under each council's own terms. Some lane lines are © OpenStreetMap contributors, available under the Open Database Licence.

## Fuel prices and firing times

`fuel/fuel.json` and `ranges/ranges.json` refresh at about 10:20 and 16:20 UTC. If a source is late or can't be read, the last good file stays and the run is marked failed.

Fuel prices are the government's Fuel Finder data, collected through [matthewgall/fuelfinder-archive](https://github.com/matthewgall/fuelfinder-archive). Firing hours come from the Ministry of Defence pages on GOV.UK. Both contain public sector information licensed under the [Open Government Licence v3.0](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/). `ranges/lanes.json` is worked out from OpenStreetMap boundaries, © OpenStreetMap contributors, Open Database Licence.
