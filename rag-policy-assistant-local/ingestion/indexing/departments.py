"""Which department owns a file, from data/departments.json: {"Compliance": ["*kyc*", "aml_*"]}.

Files that match nothing are "General", which every signed-in user can read.
"""
import json
from fnmatch import fnmatchcase
from pathlib import Path

SHARED = "General"


def load_rules(path: Path) -> dict[str, list[str]]:
    if not path.exists():
        return {}
    rules = json.loads(path.read_text(encoding="utf-8"))
    # a mistake here would publish restricted files to everyone, so refuse to guess
    if not isinstance(rules, dict) or not all(
            isinstance(patterns, list) and all(isinstance(p, str) for p in patterns) for patterns in rules.values()):
        raise ValueError(f'{path} must look like {{"Compliance": ["*kyc*"]}}')
    return rules


def department_for(name: str, rules: dict[str, list[str]]) -> str:
    matches = [department for department, patterns in rules.items()
               if any(fnmatchcase(name.lower(), pattern.lower()) for pattern in patterns)]
    if len(matches) > 1:
        raise ValueError(f"matches more than one department: {', '.join(matches)}")
    return matches[0] if matches else SHARED
