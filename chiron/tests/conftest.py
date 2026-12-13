"""Met le dossier chiron/ sur sys.path pour que les tests importent les modules à plat."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
