# v0.17.6 — Physical Post-Pack Dispatch

Corrects the post-pack resource behavior.

Previous behavior:
- assign() always built the next route starting at PTS.PICKERS.
- Therefore a resource completing at Pack could visually jump back to Pickers Zone before its next job.

New behavior:
1. Resource physically reaches Pack and drops the completed order.
2. If an order is already waiting, the same resource is assigned from its actual current position at Pack.
3. If no order is waiting, it physically travels from Pack/current position toward Pickers Zone.
4. If a new order arrives while the resource is returning, it can be dispatched from its current in-transit position rather than teleporting.
5. Only after physically reaching Pickers Zone does its state become IDLE @ PICKERS ZONE.

No change to aisle exclusivity, connector locking, demand generation, or the v0.16.2 animation loop.
