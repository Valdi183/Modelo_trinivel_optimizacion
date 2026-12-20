"""
Resolución del modelo trinivel  min_y max_z min_RRP  sum_t zeta(t)   (2)

Dos métodos:

1. ENUMERACIÓN exacta (posible porque |N'| = 8):
       para cada plan de protección maximal Y (no cabe ningún nodo más en B_P, (3)),
           peor(Y) = max { RRP(Z) : Z ataque maximal sobre N' \\ Y con coste <= B_I (4) }
       solución = argmin_Y peor(Y).
   Basta con planes MAXIMALES por la monotonía del modelo (sección 4 del artículo):
   proteger un superconjunto nunca empeora y atacar un superconjunto nunca mejora.

2. DESCOMPOSICIÓN POR RECUBRIMIENTO MODIFICADA (sección 4.1, Algoritmos 1 y 2), con los
   subproblemas RPP (protección relajada) y RIP (interdicción relajada) como problemas de
   maximización y los cortes "supervalidos".

El RRP sólo depende del conjunto de nodos DAÑADOS  D = {i : F_i = 1} = Z \\ Y  (por (10)),
así que la caché se indexa por D: cada D distinto se resuelve una sola vez.
"""

from __future__ import annotations

import itertools
import time
from dataclasses import dataclass, field

import pulp

from instance import Instancia
from rrp import crear_solver, resolver_rrp


# ---------------------------------------------------------------------------
# Evaluador del RRP con caché
# ---------------------------------------------------------------------------
class EvaluadorRRP:
    """Devuelve el valor óptimo del RRP para un conjunto de nodos dañados, con caché."""

    def __init__(self, inst: Instancia):
        self.inst = inst
        self.cache: dict[frozenset, float] = {}
        self.n_resueltos = 0          # nº de RRP realmente resueltos (fallos de caché)
        self.n_llamadas = 0

    def valor(self, protegidos, atacados) -> float:
        danados = frozenset(atacados) - frozenset(protegidos)     # F_i = z_i (1 - y_i)
        self.n_llamadas += 1
        if danados not in self.cache:
            self.n_resueltos += 1
            res = resolver_rrp(self.inst, (), danados, detalle=False, desempate=False)
            self.cache[danados] = res.valor
        return self.cache[danados]


def _coste(nodos, costes):
    return sum(costes[i] for i in nodos)


def planes_maximales(nodos, costes, presupuesto):
    """Subconjuntos S de `nodos` con coste(S) <= presupuesto a los que no se puede añadir
    ningún otro nodo sin superar el presupuesto. Orden determinista."""
    nodos = sorted(nodos)
    planes = []
    for k in range(len(nodos), -1, -1):
        for S in itertools.combinations(nodos, k):
            c = _coste(S, costes)
            if c > presupuesto + 1e-9:
                continue
            if all(c + costes[j] > presupuesto + 1e-9 for j in nodos if j not in S):
                planes.append(frozenset(S))
    return planes


# ---------------------------------------------------------------------------
# 1. Enumeración
# ---------------------------------------------------------------------------
@dataclass
class SolucionTrinivel:
    protegidos: frozenset
    atacados: frozenset
    valor: float
    metodo: str
    iteraciones: list = field(default_factory=list)
    n_rrp: int = 0
    segundos: float = 0.0
    info: dict = field(default_factory=dict)


def peor_ataque(inst: Instancia, ev: EvaluadorRRP, protegidos, B_I):
    """Problema binivel interior: max_z RRP con y fijo, por enumeración de ataques
    maximales sobre los nodos NO protegidos (atacar un protegido no tiene efecto)."""
    libres = [i for i in inst.candidatos if i not in protegidos]
    mejor_Z, mejor_v = frozenset(), ev.valor(protegidos, ())
    for Z in planes_maximales(libres, inst.CI, B_I):
        v = ev.valor(protegidos, Z)
        if v > mejor_v + 1e-9:
            mejor_Z, mejor_v = Z, v
    return mejor_Z, mejor_v


def resolver_enumeracion(inst: Instancia, B_P, B_I, ev: EvaluadorRRP | None = None):
    t0 = time.perf_counter()
    ev = ev or EvaluadorRRP(inst)
    n0 = ev.n_resueltos
    mejor = None
    planes = planes_maximales(inst.candidatos, inst.CP, B_P)
    for Y in planes:
        Z, v = peor_ataque(inst, ev, Y, B_I)
        if mejor is None or v < mejor[2] - 1e-9:
            mejor = (Y, Z, v)
    Y, Z, v = mejor
    return SolucionTrinivel(Y, Z, v, "enumeracion", n_rrp=ev.n_resueltos - n0,
                            segundos=time.perf_counter() - t0,
                            info=dict(n_planes_proteccion=len(planes)))


# ---------------------------------------------------------------------------
# 2. Descomposición por recubrimiento modificada (Algoritmos 1 y 2)
# ---------------------------------------------------------------------------
def _resolver_binario(prob):
    prob.solve(crear_solver())          # mismo solver que el RRP (CBC por defecto)
    return pulp.LpStatus[prob.status] == "Optimal"


def algoritmo_interdiccion(inst: Instancia, ev: EvaluadorRRP, Y, B_I, registro=None):
    """Algoritmo 2. Devuelve (Z*, P_inferior) para la protección Y fija."""
    Np = inst.candidatos
    W = len(Np) + 1                                   # peso de prioridad: sum|N'| + 1
    # Pasos 1-4: si el atacante puede atacarlo todo, ataca todo lo no protegido
    if _coste(Np, inst.CI) <= B_I:
        Z = frozenset(i for i in Np if i not in Y)
        return Z, ev.valor(Y, Z)
    # Paso 5: RIP inicial,  max W * sum_{y_i=0} z_i + sum_{y_i=1} z_i  s.a. (4)
    rip = pulp.LpProblem("RIP", pulp.LpMaximize)
    z = {i: pulp.LpVariable(f"z_{i}", cat="Binary") for i in Np}            # (8)
    rip += pulp.lpSum((W if i not in Y else 1) * z[i] for i in Np)
    rip += pulp.lpSum(inst.CI[i] * z[i] for i in Np) <= B_I                  # (4)
    Z, P_inf, Z_opt = frozenset(), float("-inf"), frozenset()
    k = 0
    while True:                                       # Paso 6: mientras el RIP sea factible
        k += 1
        P = ev.valor(Y, Z)                            # Paso 7: RRP para (Y, Z)
        if P > P_inf + 1e-9:                          # Pasos 8-9: mejor cota inferior
            Z_opt, P_inf = Z, P
        if registro is not None:
            registro.append(dict(paso=k, atacados=sorted(Z), valor=P, cota_inferior=P_inf))
        # Paso 10: corte supervalido: atacar al menos un nodo NO atacado en Z^s
        rip += pulp.lpSum(z[i] for i in Np if i not in Z) >= 1, f"corte_{k}"
        if not _resolver_binario(rip):                # Paso 12: RIP infactible -> fin
            break
        Z = frozenset(i for i in Np if z[i].value() > 0.5)
    return Z_opt, P_inf                               # Paso 13


def resolver_descomposicion(inst: Instancia, B_P, B_I, ev: EvaluadorRRP | None = None):
    """Algoritmo 1 (protección). Registra cada iteración como la Tabla 6 del artículo."""
    t0 = time.perf_counter()
    ev = ev or EvaluadorRRP(inst)
    n0 = ev.n_resueltos
    Np = inst.candidatos
    W = len(Np) + 1
    iteraciones = []
    # Pasos 1-2: si se puede proteger todo, el valor es 0
    if _coste(Np, inst.CP) <= B_P:
        return SolucionTrinivel(frozenset(Np), frozenset(), 0.0, "descomposicion",
                                n_rrp=0, segundos=time.perf_counter() - t0)
    # Paso 3: RPP inicial, Y = vacío, P_sup = +inf
    rpp = pulp.LpProblem("RPP", pulp.LpMaximize)
    y = {i: pulp.LpVariable(f"y_{i}", cat="Binary") for i in Np}            # (6)
    rpp += pulp.lpSum(inst.CP[i] * y[i] for i in Np) <= B_P                  # (3)
    Y, P_sup = frozenset(), float("inf")
    Y_opt = Z_opt = frozenset()
    k = 0
    while True:                                       # Paso 4: mientras el RPP sea factible
        k += 1
        sub = []
        Z, P = algoritmo_interdiccion(inst, ev, Y, B_I, registro=sub)   # Pasos 5-6
        if P < P_sup - 1e-9:                          # Pasos 7-8: mejor cota superior
            Y_opt, Z_opt, P_sup = Y, Z, P
        # D = ataque efectivo (nodos atacados y no protegidos). Ver nota en el README:
        # el corte se construye sobre D para que excluya siempre la Y actual.
        D = Z - Y
        iteraciones.append(dict(paso=k, protegidos=sorted(Y), atacados=sorted(D), valor=P,
                                cota_superior=P_sup, iter_interdiccion=len(sub)))
        if not D:                                     # Pasos 9-10: el atacante no daña nada
            break
        # Paso 11: corte supervalido: proteger al menos un nodo del último ataque
        rpp += pulp.lpSum(y[i] for i in D) >= 1, f"corte_{k}"
        # Objetivo del RPP: W * (protegidos que fueron atacados) + (otros protegidos)
        rpp.setObjective(pulp.lpSum((W if i in D else 1) * y[i] for i in Np))
        if not _resolver_binario(rpp):                # Paso 13: RPP infactible -> fin
            iteraciones.append(dict(paso=k + 1, protegidos=None, atacados=None, valor=None,
                                    cota_superior=P_sup, iter_interdiccion=0,
                                    nota="RPP infactible: fin"))
            break
        Y = frozenset(i for i in Np if y[i].value() > 0.5)
    return SolucionTrinivel(Y_opt, Z_opt - Y_opt, P_sup, "descomposicion", iteraciones,
                            n_rrp=ev.n_resueltos - n0, segundos=time.perf_counter() - t0)
