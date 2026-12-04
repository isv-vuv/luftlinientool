"""Package the minimal runtime files for DLNT into dist/DLNT_release.zip."""

from pathlib import Path
import zipfile

_REPO_ROOT = Path(__file__).resolve().parent
_DIST_DIR = _REPO_ROOT / "dist"
_OUTPUT_ZIP = _DIST_DIR / "DLNT_release.zip"

_ROOT_FILES = (
    "dlnt_GUI.py",
    "cfl_directlinenetwork_tool.py",
    "README.md",
    "README.de.md",
    "LICENSE",
    "requirements.txt",
)

_RUNTIME_DIRS = (
    "localisation",
    "documentation/de",
    "documentation/en",
    "documentation/code",
)

_EXCLUDED_DIR_NAMES = {"__pycache__"}
_EXCLUDED_SUFFIXES = {".pyc", ".pyo", ".log"}


def build_release(output_zip: Path = _OUTPUT_ZIP) -> tuple[Path, int]:
    """Create a zip archive containing only the runtime files needed to run DLNT."""
    output_zip.parent.mkdir(parents=True, exist_ok=True)
    file_count = 0

    with zipfile.ZipFile(output_zip, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        for rel_name in _ROOT_FILES:
            src = _REPO_ROOT / rel_name
            if src.is_file():
                zf.write(src, arcname=rel_name)
                file_count += 1

        for rel_dir in _RUNTIME_DIRS:
            base_dir = _REPO_ROOT / rel_dir
            if not base_dir.is_dir():
                continue
            for path in sorted(base_dir.rglob("*")):
                if not path.is_file():
                    continue
                if any(part in _EXCLUDED_DIR_NAMES for part in path.parts):
                    continue
                if path.suffix.lower() in _EXCLUDED_SUFFIXES:
                    continue
                arcname = path.relative_to(_REPO_ROOT).as_posix()
                zf.write(path, arcname=arcname)
                file_count += 1

    return output_zip, file_count


if __name__ == "__main__":
    zip_path, count = build_release()
    print(f"Created {zip_path} ({count} files)")
