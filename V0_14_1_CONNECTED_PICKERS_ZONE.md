# v0.14.1 — Connected Pickers Zone
The approved Pickers Zone is moved north and its simulation anchor moves with it.
Idle resources station there; queued jobs dispatch from there; completed resources
take the next queued job or return there when the queue is empty.

Run: `python -m uvicorn studio.app:app --host 127.0.0.1 --port 8000`
Open: `http://127.0.0.1:8000/lane-showcase`
