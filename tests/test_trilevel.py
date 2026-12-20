"""Tests del modelo trinivel: enumeración = descomposición y monotonía."""

import itertools

import pytest

from instance import crear_instancia
from trilevel import (EvaluadorRRP, peor_ataque, planes_maximales, resolver_descomposicion,
                      resolver_enumeracion)


@pytest.fixture(scope="module")
def inst():
    return crear_instancia()


@pytest.fixture(scope="module")
def ev(inst):
    # Caché compartida por todos los tests del módulo
    return EvaluadorRRP(inst)


def test_planes_maximales():
    costes = {"a": 30, "b": 30, "c": 50}
    planes = set(planes_maximales(costes, costes, 60))
    # {a,b} (60) y {c} (50; no cabe nada más) son maximales; {a} no lo es (cabe b)
    assert planes == {frozenset("ab"), frozenset("c")}
    assert planes_maximales(costes, costes, 10) == [frozenset()]


@pytest.mark.parametrize("B_P,B_I", [(0, 70), (40, 140), (80, 140), (120, 210),
                                     pytest.param(160, 280, marks=pytest.mark.lento)])
def test_enumeracion_igual_a_descomposicion(inst, ev, B_P, B_I):
    e = resolver_enumeracion(inst, B_P, B_I, ev)
    d = resolver_descomposicion(inst, B_P, B_I, ev)
    assert e.valor == pytest.approx(d.valor, abs=1e-6)
    # Las soluciones son factibles: respetan los presupuestos (3) y (4)
    for s in (e, d):
        assert sum(inst.CP[i] for i in s.protegidos) <= B_P
        assert sum(inst.CI[i] for i in s.atacados) <= B_I
        assert not (s.protegidos & s.atacados)
    # La cota superior registrada no crece y termina en el valor óptimo (Tabla 6)
    cotas = [it["cota_superior"] for it in d.iteraciones]
    assert all(a >= b - 1e-9 for a, b in zip(cotas, cotas[1:]))
    assert cotas[-1] == pytest.approx(d.valor)


@pytest.mark.lento
def test_monotonia_proteccion(inst, ev):
    """Si P ⊆ P', el peor caso con P' es <= que con P (basta comprobar P' = P ∪ {j})."""
    B_I = 140
    Np = inst.candidatos
    peor = {}
    for k in range(len(Np) + 1):
        for P in itertools.combinations(Np, k):
            peor[frozenset(P)] = peor_ataque(inst, ev, frozenset(P), B_I)[1]
    for P, v in peor.items():
        for j in Np:
            if j not in P:
                assert peor[P | {j}] <= v + 1e-6


@pytest.mark.lento
def test_monotonia_ataque(inst, ev):
    """Atacar (dañar) un superconjunto nunca mejora el RRP."""
    Np = inst.candidatos
    for k in range(len(Np)):
        for D in itertools.combinations(Np, k):
            D = frozenset(D)
            for j in Np:
                if j not in D:
                    assert ev.valor((), D | {j}) >= ev.valor((), D) - 1e-6
