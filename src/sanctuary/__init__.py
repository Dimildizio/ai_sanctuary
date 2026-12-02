"""Research toolkit for measuring coordination between language-model agents."""
from importlib.metadata import version
from pathlib import Path
import tomllib

_manifest = Path(__file__).parents[2] / "pyproject.toml"
if _manifest.is_file():
    with _manifest.open("rb") as _metadata:
        __version__ = tomllib.load(_metadata)["project"]["version"]
else:
    __version__ = version("sanctuary")
