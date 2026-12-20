"""Verificación cruzada del RRP con dos solvers distintos (CBC y HiGHS).

Con sus opciones por defecto, CBC devolvía "Optimal" con un valor peor que el óptimo en 3 de
los 256 conjuntos dañados posibles (los tres primeros casos de abajo). Con "preprocess off"
(la configuración del proyecto) coincide con HiGHS en todos ellos.
"""

import pytest

import rrp
from instance import crear_instancia

pytest.importorskip("highspy")

CASOS = [
    ("A1", "A2", "A3", "A4", "E2"),          # CBC por defecto daba 5,72 (óptimo 5,48)
    ("A3", "E1", "E2", "E3", "E4"),          # CBC por defecto daba 2,56 (óptimo 2,48)
    ("A1", "A2", "A3", "A4", "E2", "E3"),    # CBC por defecto daba 5,72 (óptimo 5,48)
    ("A2", "A3"), ("A3", "E4"), ("A4", "E2", "E4"), ("E1", "E2"),
]


@pytest.mark.parametrize("danados", CASOS)
def test_cbc_coincide_con_highs(danados):
    inst = crear_instancia()
    anterior = rrp.SOLVER
    try:
        rrp.configurar_solver("cbc")
        v_cbc = rrp.resolver_rrp(inst, (), danados, detalle=False, desempate=False).valor
        rrp.configurar_solver("highs")
        v_highs = rrp.resolver_rrp(inst, (), danados, detalle=False, desempate=False).valor
    finally:
        rrp.configurar_solver(anterior)
    assert v_cbc == pytest.approx(v_highs, abs=1e-6)
