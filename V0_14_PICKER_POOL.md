# v0.14 — Picker Pool and Order Queue

Adds the PA2 resource lifecycle:
1. Picker/forklift resources are stationed in the compact Pickers Zone.
2. Orders enter a visible order queue.
3. An idle resource takes the next queued order.
4. After completing a job, the resource immediately takes another queued order if one exists.
5. If no order is waiting, the resource returns to the Pickers Zone and becomes idle.
6. A newly arriving order can dispatch an idle resource from the Pickers Zone.

The Pickers Zone is intentionally smaller than Pack and comparable operational service areas.

Open `/lane-showcase`.
