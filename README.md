# Drone Operations Coordinator AI Agent

This implementation is updated to work with the **actual CSV/Google Sheet schema** shown in your screenshots:

- `pilot_roster`: `pilot_id,name,skills,certification,location,status,current_as,available_from`
- `drone_fleet`: `drone_id,model,capabilitie,status,location,current_as,maintenance_due`
- `project_assignments`: `project_id,client,location,required_skill,required_cert,start_date,end_date,priority,status,pilot_id,drone_id`

## What the agent does

- Roster queries + pilot status updates (write-back sync)
- Assignment matching using skill/cert/location/capability/date overlap checks
- Drone inventory checks + drone status updates
- Conflict detection for:
  - pilot double-booking
  - drone double-booking
  - missing certification
  - skill mismatch
  - drone in maintenance
  - pilot-drone location mismatch
- Urgent reassignment preemption for `High`/`Urgent` projects

## Important robustness fixes

- Handles placeholder dates like `########` (falls back safely)
- Handles comma-delimited fields (`"DGCA,NightOps"`, `"Thermal,RGB"`)
- Accepts alias/truncated column names from sheet exports

## Run locally

Install dependencies:
```bash
pip install -r requirements.txt
```

Run the Gradio UI:
```bash
python -m app.gradio_app
```

Run the CLI:
```bash
python run_agent.py
```

Quick local run (one line summary): `python -m app.gradio_app` (Gradio) or `python run_agent.py` (CLI).

## Demo prompts (Gradio or CLI)

Use this sequence to show all features:
```
find pilots
find drones
detect conflicts
assign PRJ001
urgent reassign PRJ002
```

## How to check the project is working (clear steps)

### 1) Verify required files exist
```bash
python - << 'PYCHECK'
from pathlib import Path
required = [
    'run_agent.py',
    'app/coordinator.py',
    'app/models.py',
    'app/data_store.py',
    'app/gradio_app.py',
    'data/pilot_roster.csv',
    'data/drone_fleet.csv',
    'data/project_assignments.csv',
]
missing = [p for p in required if not Path(p).exists()]
print('OK' if not missing else f'Missing: {missing}')
PYCHECK
```
Expected output: `OK`

### 2) Run automated tests
```bash
pytest -q
```
Expected output contains: `3 passed`

### 3) Run a CLI smoke test (non-interactive)
```bash
python run_agent.py << 'EOCMD'
find pilots
find drones
detect conflicts
assign PRJ001
urgent reassign PRJ002
quit
EOCMD
```
Expected behavior:
- Prints pilot/drone lists
- Prints conflict check result
- Returns clear assignment and urgent reassignment messages
- Exits cleanly on `quit`

### 4) Validate write-back in CSV mode
After performing actions, inspect persisted rows:
```bash
python - << 'PYCHECK'
import csv
for f in ['data/pilot_roster.csv','data/drone_fleet.csv','data/project_assignments.csv']:
    print('\n==', f, '==')
    with open(f, newline='', encoding='utf-8') as fh:
        for i, row in enumerate(csv.DictReader(fh), start=1):
            if i <= 3:
                print(row)
PYCHECK
```

## Google Sheets 2-way sync (optional)

Set these environment variables:
- `USE_GOOGLE_SHEETS=true`
- `GOOGLE_SERVICE_ACCOUNT_JSON='<service-account-json>'`
- `GOOGLE_SHEET_NAME='Drone Operations'` (optional override)

Worksheets:
- `Pilot Roster`
- `Drone Fleet`
- `Project Assignments`

When `USE_GOOGLE_SHEETS=true`, the Gradio UI validates the service account JSON and attempts to open the configured sheet. If it fails, it shows a friendly status message and continues in CSV mode.

### Verify write-back to Google Sheets
Run a command that changes assignments (CLI or UI) and then confirm the sheet updates:
- `assign PRJ001` or `urgent reassign PRJ002`
- Verify `pilot_id`, `drone_id`, and status fields update in the sheet

## Hugging Face Spaces (Gradio) deployment

1. Create a new Space and select **Gradio** SDK with **CPU** hardware.
2. Set the Space repository to this project (or push this repo to the Space).
3. Add secrets (Settings → Secrets):
   - `USE_GOOGLE_SHEETS=true`
   - `GOOGLE_SERVICE_ACCOUNT_JSON` (full JSON value)
   - Optional: `GOOGLE_SHEET_NAME`
4. Ensure the entrypoint is `app/gradio_app.py` (Gradio launches automatically).

Quick test commands (local):
```bash
pip install -r requirements.txt
python -m app.gradio_app
pytest -q
```

## Additional Deployment Notes

- To deploy the Gradio demo to Hugging Face Spaces:
    1. Create a new Space using the Gradio SDK (CPU is fine for this demo).
    2. Push this repository to the Space or link it as the repository source.
    3. In the Space settings → Secrets, add:
         - `USE_GOOGLE_SHEETS=true`
         - `GOOGLE_SERVICE_ACCOUNT_JSON` (paste full service-account JSON value)
         - Optional: `GOOGLE_SHEET_NAME` if you didn't use the default name `Drone Operations`.
    4. The Space will run `app/gradio_app.py` (Gradio) and expose a public URL. Monitor the logs for any Sheets authentication errors and ensure the target sheet is shared with the service account email.

Note: If you encounter a 403 insufficient authentication scopes error, enable both the Google Sheets API and Google Drive API for the GCP project and ensure the service account has been granted Editor access on the target sheet.

