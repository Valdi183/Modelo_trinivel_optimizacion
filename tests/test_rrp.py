"""Tests del tercer nivel (RRP)."""

import math

import pytest

from instance import crear_instancia
from rrp import resolver_rrp


@pytest.fixture(scope="module")
def inst():
    return crear_instancia()


# --- F_i = z_i (1 - y_i): restricciones (10) / (54)-(56) -------------------------------
@pytest.mark.parametrize("y,z,F_esperado", [(0, 0, 0), (0, 1, 1), (1, 0, 0), (1, 1, 0)])
def test_F_igual_z_por_1_menos_y(inst, y, z, F_esperado):
    res = resolver_rrp(inst, protegidos={"A1"} if y else set(),
                       atacados={"A1"} if z else set(), detalle=False)
    assert res.F["A1"] == F_esperado == z * (1 - y)
    # el resto de candidatos no está dañado
    assert all(f == 0 for i, f in res.F.items() if i != "A1")


def test_sin_dano_no_hay_perdida(inst):
    # Sin ataque, o con el nodo atacado protegido, el rendimiento es 1 en todo t
    assert resolver_rrp(inst, (), (), detalle=False).valor == pytest.approx(0, abs=1e-6)
    assert resolver_rrp(inst, ("A4",), ("A4",), detalle=False).valor == pytest.approx(0, abs=1e-6)


# --- Duración de la reparación = ceil(1/lambda): (30)-(32), (58), (18) ---------------
@pytest.mark.parametrize("nodo", crear_instancia().candidatos)
def test_duracion_reparacion(inst, nodo):
    res = resolver_rrp(inst, (), (nodo,))
    assert len(res.calendario) == 1
    c = res.calendario[0]
    assert c["nodo"] == nodo
    assert c["fin"] - c["inicio"] + 1 == math.ceil(1 / inst.lam[nodo])
    # (18): nunca operativo en t = 1; (58): operativo justo el periodo siguiente al fin
    assert not res.operativo[nodo][1]
    for t in range(1, inst.T + 1):
        assert res.operativo[nodo][t] == (t >= c["fin"] + 1)


def test_un_equipo_un_nodo_por_periodo(inst):
    # Se atacan los 4 candidatos de agua: un único equipo debe repararlos en serie (39)
    agua = [i for i in inst.candidatos if inst.nodos[i]["red"] == "agua"]
    res = resolver_rrp(inst, (), agua)
    tramos = sorted((c["inicio"], c["fin"]) for c in res.calendario if c["red"] == "agua")
    assert len(tramos) == 4
    for (a1, b1), (a2, b2) in zip(tramos, tramos[1:]):
        assert b1 < a2, "dos reparaciones simultáneas del mismo equipo"
    # (31): todo se repara dentro del horizonte
    assert max(b for _, b in tramos) <= inst.T
    assert sum(b - a + 1 for a, b in tramos) == sum(inst.duracion(i) for i in agua)


# --- Interdependencia (40): un hijo no tiene servicio si su padre está caído ----------
def _flujo_por(res, nodo, t):
    return sum(abs(v) for (i, j), v in res.flujo[t].items() if nodo in (i, j))


def test_hijo_sin_servicio_si_padre_caido(inst):
    # E1 depende de A3. Se ataca A3 (no E1): E1 no puede mover flujo hasta que A3 funcione.
    res = resolver_rrp(inst, (), ("A3",))
    fin_A3 = res.calendario[0]["fin"]
    for t in range(1, inst.T + 1):
        if t <= fin_A3:
            assert res.estado["E1"][t] == "cascada"
            assert _flujo_por(res, "E1", t) == pytest.approx(0, abs=1e-6)
        else:
            assert res.estado["E1"][t] == "operativo"
    # Al caer los padres de ambas centrales (A2 y A3) la red eléctrica se queda sin servicio
    res2 = resolver_rrp(inst, (), ("A2", "A3"), detalle=False)
    assert res2.phi_red["electricidad"][1] == pytest.approx(0, abs=1e-6)


def test_dependencia_opcional_agua_de_electricidad():
    inst2 = crear_instancia(dependencia_agua_de_electricidad=True)
    res = resolver_rrp(inst2, (), ("E4",))
    assert res.estado["A4"][1] == "cascada"
    assert _flujo_por(res, "A4", 1) == pytest.approx(0, abs=1e-6)
    # sin la dependencia, atacar E4 no afecta al agua
    res_sin = resolver_rrp(crear_instancia(), (), ("E4",), detalle=False)
    assert res_sin.phi_red["agua"][1] == pytest.approx(1)
    assert res.phi_red["agua"][1] < 1


def test_desempate_no_cambia_el_valor(inst):
    a = resolver_rrp(inst, (), ("A3", "E4"), desempate=False, detalle=False).valor
    b = resolver_rrp(inst, (), ("A3", "E4"), desempate=True).valor
    assert a == pytest.approx(b, abs=1e-6)
