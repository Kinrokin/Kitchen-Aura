import sys
import os
from pathlib import Path

# Get the absolute path to the project root directory (where this conftest.py lives)
project_root = Path(__file__).parent.resolve()

print(f"\n[conftest.py] 📣 Injecting project root into sys.path: {project_root}\n")

# Insert the project root at the beginning of the path
sys.path.insert(0, str(project_root))

# --- Diagnostic Print ---
print(f"[conftest.py] 📣 Current CWD: {os.getcwd()}")
print("[conftest.py] 📣 Current sys.path (post-injection):")
for p in sys.path:
    print(f"  -> {p}")
print("-" * 20)