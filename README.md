# Unsurfaced closures

Daily check of council traffic orders on byways and unsurfaced roads in England and Wales. The result is `closures/closures.json`, which the Unsurfaced map reads.

- **It runs by itself.** New closures go live the same day. A lane reopens once its order has been missing from a healthy source for 14 days in a row.
- A "Closures to check" issue opens only when something needs a person: a source down for a week, or a change too big to trust. It closes itself when the fault clears.
- If a source fails or suddenly shrinks, the last good copy is kept and flagged.

This is not legal advice and it is not complete. Signs on the ground always win.

## Sources
Council traffic order lists, most of them collected by [LPSD-1/trailblazer-datasets](https://github.com/LPSD-1/trailblazer-datasets). Contains public sector information licensed under the Open Government Licence v3.0, and council data published under each council's own terms. Some lane lines are © OpenStreetMap contributors, available under the Open Database Licence.
