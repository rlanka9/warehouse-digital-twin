# v0.25.41.7 — Single-Writer DES Playback

Fixes the v0.25.41.6 regression where route position was normalized by the total duration of all currently buffered future edges. As the streaming buffer grew, that denominator changed and could move a forklift backward/forward on the same journey, appearing as flicker.

The renderer now has exactly one authoritative X/Y calculation from the active DES edge interval. Buffer growth cannot alter a past/current position. Gaps between edges remain genuine DES waits. No layout or routing data is changed.
