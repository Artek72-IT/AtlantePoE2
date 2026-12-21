"""Copies the Atlas between this repository and a project of AgentSwarmManager.

  py -I scripts/sync.py to-project   <project folder>   repository -> project (tool, engine, web page, documents)
  py -I scripts/sync.py from-project <project folder>   project -> repository (computed data, reviews, Build folder)

The project folder is the one with PrivateTools, WebAddons and ProjectDocuments, e.g. Progetti/23-AtlantePoE2.
Path of Building (atlas/pob) and luahost.exe are never copied: each side keeps its own.
"""
import shutil
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SKIP = {"pob", "engines", "runs", "vecchie", "__pycache__", "luahost.exe", "progress.json",
        "atlas_trappole_con_bacchetta.jsonl"}

# (path in the repository, path in the project, what goes to the project, what comes back)
PAIRS = [
    ("atlas", "PrivateTools/atlas", True, False),
    ("atlas/data", "PrivateTools/atlas/data", False, True),
    ("web/atlante", "WebAddons/atlante", True, False),
    ("docs", "ProjectDocuments", True, False),
    ("docs/Build", "ProjectDocuments/Build", False, True),
]


def copy_tree(source, target, skip_data):
    for item in source.rglob("*"):
        relative = item.relative_to(source)
        if any(part in SKIP for part in relative.parts) or "_prima_" in item.name:
            continue
        if skip_data and relative.parts[0] == "data":
            continue
        if item.is_file():
            destination = target / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(item, destination)


def main():
    if len(sys.argv) != 3 or sys.argv[1] not in ("to-project", "from-project"):
        sys.exit(__doc__)
    project = Path(sys.argv[2]).resolve()
    if not (project / "PrivateTools").is_dir():
        sys.exit(f"{project} is not a project of the Manager (no PrivateTools folder)")
    for repo_path, project_path, to_project, from_project in PAIRS:
        if sys.argv[1] == "to-project" and to_project:
            # the computed data stay in the project: a new computation there must not be overwritten
            copy_tree(REPO / repo_path, project / project_path, skip_data=repo_path == "atlas")
        elif sys.argv[1] == "from-project" and from_project:
            copy_tree(project / project_path, REPO / repo_path, skip_data=False)
    print(f"{sys.argv[1]}: done ({project})")


if __name__ == "__main__":
    main()
