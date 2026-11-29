"""Para que las pruebas encuentren la pantalla, que va en su propia carpeta, fuera de src/."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
