"""Windows + conda: make Qt bind to Windows' ICU, not conda-forge's.

The PySide6 wheel's Qt6Core.dll links Windows' unversioned ``icuuc.dll``.
conda-forge's ``icu`` package (pulled in by harfbuzz/libxml2) puts its own
``Library\\bin\\icuuc.dll`` (ICU 78, versioned symbols) on the env's DLL search
path, so importing QtCore fails with "DLL load failed while importing QtCore:
The specified procedure could not be found" (WinError 127).

Loading the system copy first makes the loader reuse it for Qt's import. This
must run before the first PySide6 import, so ``titan_desktop/__init__.py`` calls it.
"""

from __future__ import annotations

import os
import sys


def preload_system_icu() -> None:
    if sys.platform != "win32":
        return
    import ctypes

    system_icu = os.path.join(
        os.environ.get("SystemRoot", r"C:\Windows"), "System32", "icuuc.dll"
    )
    if os.path.exists(system_icu):
        try:
            ctypes.WinDLL(system_icu)
        except OSError:
            pass
