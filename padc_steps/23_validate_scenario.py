from pathlib import Path
import argparse, json, shutil, sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from padc_app.scenario.scenario_model import load_scenario, scenario_summary, ScenarioValidationError

def main():
    p=argparse.ArgumentParser(description="Stage 23: validate/register a digital-twin scenario")
    p.add_argument("--scenario",required=True)
    p.add_argument("--registry-dir",default="work/scenarios")
    p.add_argument("--validate-only",action="store_true")
    a=p.parse_args()

    try:
        s=load_scenario(a.scenario)
    except ScenarioValidationError as e:
        print(json.dumps({"status":"INVALID","errors":str(e).splitlines()},indent=2))
        raise SystemExit(2)

    registered=None
    if not a.validate_only:
        registry=Path(a.registry_dir)
        registry.mkdir(parents=True,exist_ok=True)
        registered=registry/f"{s.scenario.id}.yaml"
        shutil.copy2(a.scenario,registered)

    print(json.dumps({
        "status":"VALID",
        "scenario":scenario_summary(s),
        "registered_path":str(registered) if registered else None
    },indent=2))

if __name__=="__main__":
    main()
