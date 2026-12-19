import os
import sys

# Permite importar los módulos de src/ (instance, rrp, ...) desde los tests
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
