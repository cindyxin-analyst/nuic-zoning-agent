from __future__ import annotations

import importlib
from importlib import metadata


DEPENDENCIES = {
    "PyYAML": "yaml",
    "Shapely": "shapely",
    "PyProj": "pyproj",
    "Streamlit": "streamlit",
    "Pydantic": "pydantic",
}


def verify_runtime_dependencies(
    dependencies: dict[str, str] | None = None,
) -> tuple[bool, list[str]]:
    results: list[str] = []
    ready = True
    for package_name, module_name in (dependencies or DEPENDENCIES).items():
        try:
            importlib.import_module(module_name)
            version = metadata.version(package_name)
            results.append(f"{package_name}: ready ({version})")
        except (ImportError, metadata.PackageNotFoundError):
            ready = False
            results.append(f"{package_name}: missing")
    if not ready:
        results.append("Install runtime dependencies with: python -m pip install -r requirements.txt")
    return ready, results


def main() -> int:
    ready, results = verify_runtime_dependencies()
    print("\n".join(results))
    return 0 if ready else 1


if __name__ == "__main__":
    raise SystemExit(main())
