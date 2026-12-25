"""Policy type, effective date and access level of a file. Nothing is invented: unknown values stay empty
(the access level defaults to "Internal Use"; "Restricted" needs the full-access code).

Order: data/metadata.json {"*kyc*": {"policy_type": "KYC", "effective_date": "2026-04-01"}},
then "key: value" front matter at the top of a .md or .txt file.
"""
import json
import re
from datetime import date
from fnmatch import fnmatchcase
from pathlib import Path

KEYS = ("policy_type", "effective_date", "access_level")
DEFAULTS = {"policy_type": "General", "effective_date": "", "access_level": "Internal Use"}
# "Restricted" is readable only with the full-access code, whatever the department
ACCESS_LEVELS = ("Public", "Internal Use", "Restricted")


def _check(values: dict, where: str) -> dict:
    for key, value in values.items():
        if key not in KEYS or not isinstance(value, str):
            raise ValueError(f"{where}: only {', '.join(KEYS)} text values are allowed")
    if values.get("effective_date"):
        date.fromisoformat(values["effective_date"])
    if values.get("access_level") and values["access_level"] not in ACCESS_LEVELS:
        raise ValueError(f"{where}: access_level must be one of {', '.join(ACCESS_LEVELS)}")
    return values


def load_rules(path: Path) -> dict:
    if not path.exists():
        return {}
    rules = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(rules, dict) or not all(isinstance(v, dict) for v in rules.values()):
        raise ValueError(f'{path} must look like {{"*kyc*": {{"policy_type": "KYC"}}}}')
    return {pattern: _check(values, str(path)) for pattern, values in rules.items()}


def front_matter(path: Path) -> dict:
    if path.suffix.lower() not in (".md", ".txt"):
        return {}
    with open(path, encoding="utf-8", errors="ignore") as handle:
        head = handle.read(2000)
    block = re.match(r"\A---\r?\n(.*?)\r?\n---\r?\n", head, re.S)
    if not block:
        return {}
    values = {}
    for line in block.group(1).splitlines():
        key, separator, value = line.partition(":")
        if separator and key.strip() in KEYS:
            values[key.strip()] = value.strip().strip("\"'")
    return _check(values, path.name)


def metadata_for(path: Path, rules: dict) -> dict:
    found = {}
    for pattern, values in rules.items():
        if fnmatchcase(path.name.lower(), pattern.lower()):
            found.update(values)
    return {**DEFAULTS, **front_matter(path), **found}
