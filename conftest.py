"""
Pin the suite to this checkout: put the repo root first on sys.path so
`import granted` always resolves here, never to a copy of the package
installed elsewhere in the environment (which would let the in-process
tests and the subprocess CLI tests silently exercise different code).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
