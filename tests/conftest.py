from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from cookiecutter.main import cookiecutter

import helpers


@dataclass(frozen=True)
class GeneratedProject:
    profile: str
    path: Path
    context: dict[str, Any]


@pytest.fixture(scope="session")
def generated_projects(tmp_path_factory: pytest.TempPathFactory) -> dict[str, GeneratedProject]:
    """Generate every representative profile once via the real cookiecutter API."""
    output_root = tmp_path_factory.mktemp("generated")
    projects: dict[str, GeneratedProject] = {}
    for profile, overrides in helpers.PROFILES.items():
        output_dir = output_root / profile
        output_dir.mkdir()
        project_dir = cookiecutter(
            str(helpers.REPO_ROOT),
            no_input=True,
            extra_context=overrides,
            output_dir=str(output_dir),
        )
        projects[profile] = GeneratedProject(
            profile=profile,
            path=Path(project_dir),
            context=helpers.build_context(overrides),
        )
    return projects
