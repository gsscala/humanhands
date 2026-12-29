"""One simulated person who moves, clicks, scrolls, and types like the people recorded."""

from importlib.metadata import PackageNotFoundError, version

from .actions import Action, Device
from .devices import Desktop
from .human import AsyncHuman, Human
from .people import Person

try:
    __version__ = version("humanhands")
except PackageNotFoundError:
    __version__ = "0+unknown"

__all__ = [
    "Action",
    "AsyncHuman",
    "Desktop",
    "Device",
    "Human",
    "Person",
    "__version__",
]
