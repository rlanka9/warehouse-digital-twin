# C0 — Product engineering foundation
Application baseline: v51.2B.8.9.62.2.1. This is a development repository bootstrap, not a new application release.

## Windows local setup
Extract repository into a new folder, not over an existing installation. Review files for proprietary content before pushing to a private repository. Install Git, Python 3.13, Node 22 and Chrome or Chromium (available on PATH). Then:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
python tools/check.py fast
python tools/check.py integration
python tools/check.py full
python -m uvicorn studio.app:app --host 127.0.0.1 --port 8000 --reload
```
On Windows the existing browser test searches PATH for `chromium` or `google-chrome`; use the executable name `chrome` if necessary (supported by the bootstrap's test adjustment), and ensure its directory is on PATH. Reload the browser for static HTML/JS edits. Stop the development server with Ctrl+C. Use a separate WDT_DATA_DIR for development if needed.

## Git workflow
Create an empty private GitHub repository. Locally run `git init -b main`, `git add .`, `git status`, `git commit -m "Bootstrap C0 from validated baseline"`, `git remote add origin <private repository URL>`, `git push -u origin main`. Never add private fixtures. Require the regression check on main via branch protection. Work on branches such as `fix/traffic-policy-persistence`. The included GitHub Actions definitions are ready for configuration; their hosted execution has not been verified here.

## Test layers
- `python tools/check.py fast`: selected traffic components; specify file paths to target other modules.
- `python tools/check.py integration`: existing Designer Chromium persistence and backend handoff regression. It uses a small synthetic model and substitutes storage/download transport, so it does not establish PADC fidelity.
- `python tools/check.py full`: entire existing suite, isolated from user state. Any skip or failure fails the gate.
- `python release.py --version v51.2B.8.9.62.2.1 --out dist --min-tests 396`: verified release archive, central/API version, JS syntax, regression and checksums. Use actual new version when releasing a feature.

## PA2/PADC gate (pending)
Recovered model is a portfolio containing NYDC and PADC. Keep original private and immutable. The regression must exercise real browser storage on the actual site origin, select PADC, input 2 m/4 s/2 mph, click Save, compare authoritative and displayed values, export actual file, reload it, verify graph and API live policy. Capture errors including quota, serialization and integrity guard. Do not substitute synthetic data or declare success if layout application is blocked. Preserve a private diagnostic report and a sanitized reference fixture for CI. Existing PA2-oriented configuration examples are not a substitute for this recovered layout.

## Backlog
P0: reproduce/fix policy persistence, capture entered/committed/persisted/exported/applied stages.
P1: parking authoring, distinct connected positions, separation and capacity preflight.
P2: traffic policy validation and operational rule enforcement, wait/deadlock telemetry.
P3: scenario comparison, process modeling, live RTLS/WMS, closed-loop WES.
