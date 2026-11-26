# v0.25.27 — Manual Path Connection

Built on the recovery-safe v0.25.26 branch.

## Manual connection workflow
1. Select the aisle/travel path to extend.
2. Click **Connect to Path Manually**.
3. Click the green endpoint handle to choose the end to extend.
4. Click the exact desired location on a compatible central/target travel path.
5. The target path is split at the clicked location and the selected endpoint is moved to the same junction, producing a real routing-graph connection.

## Interaction safeguards
- During target selection, non-path warehouse objects stop intercepting clicks.
- Compatible path hit corridors are widened to make dense central routes easier to select.
- The target route highlights on hover.
- Mode compatibility is enforced.
- Escape cancels target-selection mode.
- Automatic **Connect to Nearest Route** remains available as a separate convenience action.
- Existing project integrity/autosave protection remains in place.

## Validation
- JavaScript syntax: passed (`node --check`).
- Python regression suite: 170 passed.
