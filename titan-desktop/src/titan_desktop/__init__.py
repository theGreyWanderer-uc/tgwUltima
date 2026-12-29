"""titan-desktop: a Qt Quick front end for TITAN (titan-ultima).

Layers, outermost first:

* ``qml/``      -- the UI. Talks only to the backend objects set as context properties.
* ``backend/``  -- QObjects and models that QML binds to. No titan imports.
* ``adapter/``  -- the only code that imports ``titan``. Plain Python, Qt-free, testable.
"""

from ._version import __version__
from ._winfix import preload_system_icu

preload_system_icu()  # before anything imports PySide6; see _winfix.py

__all__ = ["__version__"]
