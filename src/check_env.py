"""Environment and Dependency Checker for LinkedIn Lead Generation System.
Checks each package in requirements.txt one-by-one, reports status, and auto-installs missing ones.
"""
import sys
import subprocess
import importlib.util
from pathlib import Path

# Mapping of PyPI package names to their python import module names (where they differ)
PACKAGE_MODULE_MAP = {
    "beautifulsoup4": "bs4",
    "python-dotenv": "dotenv",
    "google-generativeai": "google.generativeai",
    "pydantic": "pydantic",
    "requests": "requests",
    "pandas": "pandas",
    "tqdm": "tqdm",
    "colorama": "colorama",
    "lxml": "lxml",
    "fastapi": "fastapi",
    "uvicorn": "uvicorn"
}

def clean_pkg_spec(line: str) -> tuple[str, str]:
    """Extracts raw package name and full requirement specification."""
    line = line.strip()
    if not line or line.startswith("#"):
        return "", ""
    # Split on specifiers like >=, ==, <=, ~, <, >
    import re
    match = re.split(r"(>=|<=|==|~=|<|>)", line)
    pkg_name = match[0].strip()
    return pkg_name, line

def is_pkg_installed(pkg_name: str) -> bool:
    """Checks if package can be imported or is in metadata."""
    module_name = PACKAGE_MODULE_MAP.get(pkg_name.lower(), pkg_name.replace("-", "_"))
    try:
        # Check metadata first (Python 3.8+)
        from importlib.metadata import version
        version(pkg_name)
        return True
    except Exception:
        pass

    # Fallback to module spec check
    try:
        spec = importlib.util.find_spec(module_name)
        return spec is not None
    except Exception:
        return False

def get_installed_version(pkg_name: str) -> str:
    try:
        from importlib.metadata import version
        return version(pkg_name)
    except Exception:
        return "installed"

def check_and_install_all(req_path: str = "requirements.txt") -> bool:
    req_file = Path(req_path)
    if not req_file.exists():
        print(f"[!] Error: '{req_path}' file nahi mili!")
        return False

    with open(req_file, "r", encoding="utf-8") as f:
        lines = f.readlines()

    specs = []
    for line in lines:
        name, spec = clean_pkg_spec(line)
        if name:
            specs.append((name, spec))

    print("=" * 64)
    print("      🔍 LINKEDIN LEAD GENERATION - SYSTEM REQUIREMENT CHECK    ")
    print("=" * 64)
    print(f"Total libraries to check: {len(specs)}\n")

    installed_count = 0
    missing_count = 0
    failed_count = 0

    for idx, (pkg_name, full_spec) in enumerate(specs, 1):
        print(f"[{idx}/{len(specs)}] Checking '{pkg_name}'...", end=" ", flush=True)

        if is_pkg_installed(pkg_name):
            ver = get_installed_version(pkg_name)
            print(f"✅ Already Installed (v{ver})")
            installed_count += 1
        else:
            print("⚠️ MISSING!")
            print(f"    ➡️ Installing '{full_spec}' via pip... please wait...")
            cmd = [sys.executable, "-m", "pip", "install", full_spec]
            res = subprocess.run(cmd, capture_output=True, text=True)
            if res.returncode == 0:
                ver = get_installed_version(pkg_name)
                print(f"    ✅ Successfully installed '{pkg_name}' (v{ver})!")
                installed_count += 1
                missing_count += 1
            else:
                print(f"    ❌ Failed to install '{pkg_name}':")
                print(res.stderr[:300])
                failed_count += 1

    print("\n" + "=" * 64)
    if failed_count == 0:
        print("🎉 SUCCESS: Sabhi jaroori libraries system mein installed hain!")
        if missing_count > 0:
            print(f"   ({missing_count} nayi libraries successfully install kar di gayi)")
        print("=" * 64)
        return True
    else:
        print(f"⚠️ {failed_count} library install hone mein dikkat aayi. Please internet check karein.")
        print("=" * 64)
        return False

if __name__ == "__main__":
    req_file = sys.argv[1] if len(sys.argv) > 1 else "requirements.txt"
    success = check_and_install_all(req_file)
    sys.exit(0 if success else 1)
