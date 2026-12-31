import json
import re
import warnings
from functools import lru_cache
from pathlib import Path

data_dir = Path(__file__).parent.joinpath("data")

re_version = re.compile(r"(\d+)(?:\.(\d+))?(?:\.(\d+))?")
re_version_file = re.compile(r"(\d{1,2})(\d)(\d{1,2})")


@lru_cache
def _find_version_files():
    """Return the available defaults files by version, e.g. (13, 0, 2)."""
    version_files = {}
    for path in data_dir.glob("*.json"):
        match = re_version_file.fullmatch(path.stem)
        if match:
            version_files[tuple(int(part) for part in match.groups())] = path
    return version_files


@lru_cache
def load_defaults(version):
    """Return the parameter defaults for a Gurobi version, given as e.g. "13.0.2".

    If there is no file for this version, use the closest earlier version, or the
    oldest one if there is none. Defaults are not expected to change in technical
    releases, so only warn if the major or minor version differs.
    """
    match = re_version.match(version)
    if match is None:
        raise ValueError(f"Invalid Gurobi version: {version}")
    wanted = tuple(int(part or 0) for part in match.groups())
    version_files = _find_version_files()
    found = max(
        (known for known in version_files if known <= wanted),
        default=min(version_files),
    )
    if found[:2] != wanted[:2]:
        warnings.warn(
            f"No parameter defaults available for Gurobi {version}, "
            f"using those of {'.'.join(map(str, found))}",
            RuntimeWarning,
        )
    with version_files[found].open() as infile:
        return json.load(infile)
