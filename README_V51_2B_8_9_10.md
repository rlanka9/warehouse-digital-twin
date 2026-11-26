# Warehouse Digital Twin v51.2B.8.9.10

This build fixes post-drop material movement so transport modes are executable resource semantics rather than animation hints.

For forklift/AMR legs, material waits for a carrier, the carrier travels to pickup, material attaches, the loaded carrier follows the travel network, material detaches at the destination, and the carrier is released.

Conveyor legs remain independently transported by the conveyor network.

Picking vehicle work and post-drop transport share the configured vehicle capacity.
