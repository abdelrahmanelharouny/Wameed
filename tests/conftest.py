import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]

# Ensure the src layout package is importable without installation too.
sys.path.insert(0, str(REPO_ROOT / "src"))


@pytest.fixture(scope="session")
def repo_root() -> Path:
    return REPO_ROOT


@pytest.fixture(scope="session")
def ontology_path(repo_root) -> Path:
    return repo_root / "configs" / "ontology" / "wameed_ontology_v1.yaml"


@pytest.fixture(scope="session")
def registry_path(repo_root) -> Path:
    return repo_root / "docs" / "datasets" / "dataset_registry.yaml"
