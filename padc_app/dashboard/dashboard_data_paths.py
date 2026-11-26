from pathlib import Path

def historical_root(root: Path) -> Path:
    return Path(root)

def production_root(root: Path) -> Path:
    root = Path(root)
    if root.name.lower() == "production":
        return root
    return root.parent / "production"

def canonical_root(root: Path) -> Path:
    return production_root(root) / "canonical"

def production_results_root(root: Path) -> Path:
    return production_root(root) / "results"
