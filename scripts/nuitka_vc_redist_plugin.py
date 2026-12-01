"""Nuitka user plugin to bundle and verify official Microsoft VC++ CRT DLLs."""

from __future__ import annotations

import os
import shutil
import stat
import sys
from pathlib import Path

from nuitka.plugins.PluginBase import NuitkaPluginBase

_SCRIPTS_DIR = str(Path(__file__).resolve().parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

from vc_runtime import (  # noqa: E402
    OPTIONAL_CRT_DLLS,
    REQUIRED_CRT_DLLS,
    collect_crt_dll_paths,
    find_official_vc_redist_crt_dir,
    format_missing_vc_redist_error,
    format_version,
    get_pe_file_version,
)


class HeyNovaVCRedistPlugin(NuitkaPluginBase):
    """Ensure all required official Microsoft VC++ CRT DLLs are bundled and verified."""

    plugin_name = __file__
    plugin_desc = "Bundle and validate official Microsoft Visual C++ CRT redistributable DLLs for HeyNova."

    def __init__(self):
        super().__init__()
        self._crt_dir: Path | None = None
        self._crt_dlls: list[Path] = []
        self._emitted = False

    def _ensure_crt_resolved(self) -> Path:
        if self._crt_dir is not None:
            return self._crt_dir

        crt_dir, searched = find_official_vc_redist_crt_dir()
        if crt_dir is None:
            self.sysexit(format_missing_vc_redist_error(searched))

        try:
            self._crt_dlls = collect_crt_dll_paths(crt_dir)
        except Exception as exc:
            self.sysexit(str(exc))

        self._crt_dir = crt_dir
        return crt_dir

    def onCompilationStartChecks(self):
        if os.name == "nt":
            crt_dir = self._ensure_crt_resolved()
            self.info(f"Using official VC++ CRT redistributable directory: {crt_dir}")

    def getExtraDlls(self, module):
        if os.name != "nt" or self._emitted or not module.isMainModule():
            return

        self._ensure_crt_resolved()
        self._emitted = True

        for dll_path in self._crt_dlls:
            yield self.makeDllEntryPoint(
                source_path=str(dll_path),
                dest_path=dll_path.name,
                module_name=None,
                package_name=None,
                reason="Official Microsoft Visual C++ Redistributable CRT DLL",
            )

    def onStandaloneDistributionFinished(self, dist_dir):
        if os.name != "nt":
            return

        dist_path = Path(dist_dir)
        crt_dir = self._ensure_crt_resolved()

        expected_dlls = list(REQUIRED_CRT_DLLS)
        for opt_name in OPTIONAL_CRT_DLLS:
            if (crt_dir / opt_name).is_file():
                expected_dlls.append(opt_name)

        missing_runtime = [name for name in expected_dlls if not (dist_path / name).is_file()]
        if missing_runtime:
            self.sysexit(
                "Error, standalone distribution is missing required VC++ runtime DLLs at root: "
                + ", ".join(missing_runtime)
            )

        # Ensure Nuitka's "inside" preference for PySide6-bundled CRT DLLs (e.g. 14.44)
        # never downgrades newer official VC\Redist CRT DLLs (while keeping Python 3.14's
        # newer vcruntime140*.dll when its version is already >= VC\Redist).
        for src_dll in self._crt_dlls:
            src_ver = get_pe_file_version(src_dll)
            targets = [dist_path / src_dll.name] + [
                p for p in dist_path.rglob(src_dll.name) if p != (dist_path / src_dll.name)
            ]
            for dest_dll in targets:
                dest_ver = get_pe_file_version(dest_dll)
                if src_ver is not None and (dest_ver is None or dest_ver < src_ver):
                    if dest_dll.exists():
                        os.chmod(dest_dll, stat.S_IWRITE)
                    shutil.copy2(src_dll, dest_dll)
                    self.info(
                        f"Upgraded {dest_dll.relative_to(dist_path)} from "
                        f"{format_version(dest_ver)} to {format_version(src_ver)}."
                    )

        pyside6_dir = dist_path / "PySide6"
        if not any(pyside6_dir.rglob("qwindows.dll")):
            self.sysexit(
                "Error, PySide6 Qt platform plugin (qwindows.dll) was not bundled into the distribution."
            )

        root_dir = Path(__file__).resolve().parent.parent
        for folder_name in ("assets", "docs"):
            if not (dist_path / folder_name).is_dir():
                self.sysexit(f"Error, required data directory '{folder_name}' missing from distribution.")

        if (root_dir / "models").is_dir() and not (dist_path / "models").is_dir():
            self.sysexit("Error, required 'models' directory missing from distribution.")

        self.info(
            "Verified VC++ CRT DLLs (%s), PySide6 platform plugin, assets, docs, and models in '%s'."
            % (", ".join(expected_dlls), dist_dir)
        )
