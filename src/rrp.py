"""
Tercer nivel del modelo: Problema de Restauración (RRP, "Relaxed Restoration Problem").

Dadas la protección y (nivel 1) y el ataque z (nivel 2), el defensor decide cómo asignar
y programar los equipos de reparación y cómo enrutar el flujo en cada periodo para

    minimizar  sum_t zeta(t)                                                    (2)
    zeta(t) = 1 - (sum_k sum_i w_it * eta_it) / (sum_k sum_i w_it * eta_ite)    (1)

sujeto a las restricciones (9)–(50) del artículo, en su versión lineal (51)–(58).

Como en el caso de estudio sólo se protegen/atacan NODOS, se usan las restricciones de
nodos: (10)->(54)-(56), (13), (14), (16), (18), (19)-(23), (25), (26), (30), (31), (32),
(34)->(58), (36), (38), (39), (40) y la naturaleza de las variables (41)-(50).
Las de arcos (9), (11), (12), (15), (17), (24), (27)-(29), (33), (35), (37) no aparecen
porque A' = ∅.

Variables (Tabla 2 del artículo) -> nombre en el código:
    eta_it       demanda atendida en i en t           -> eta[i, t]
    x_ijt        flujo de i a j en t                  -> x[i, j, t]   (dos sentidos por arco)
    F_i          1 si el nodo i queda dañado          -> F[i]
    alpha_i      1 si el nodo i sigue operativo       -> alpha[i]
    alpha'_irt   1 si el equipo r repara i en t       -> ap[i, r, t]
    beta_it      1 si i está reactivado (reparado) en t -> beta[i, t]
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field

import pulp

from instance import REDES, Instancia

EPS = 1e-3          # ε de (14): 0 < ε < 1
TOL = 1e-6


# ---------------------------------------------------------------------------
# Solver
# ---------------------------------------------------------------------------
# Por defecto CBC (incluido en PuLP 2.x), con gap de optimalidad nulo y SIN preprocesado.
# Motivo: con las opciones por defecto, CBC devolvió "Optimal" en 3 de los 256 posibles
# conjuntos de nodos dañados con un valor peor que el óptimo real (p. ej. 5,72 en lugar de
# 5,48 para D = {A1, A2, A3, A4, E2}); lo detectó la comprobación de monotonía. Con
# "preprocess off" coincide con HiGHS en los 256 casos (tests/test_solver.py).
# Alternativa: HiGHS (paquete highspy), más rápido; se elige con configurar_solver("highs")
# o con la variable de entorno TRINIVEL_SOLVER=highs.
SOLVER = os.environ.get("TRINIVEL_SOLVER", "cbc").lower()


def configurar_solver(nombre: str):
    global SOLVER
    assert nombre in ("cbc", "highs"), nombre
    SOLVER = nombre


def crear_solver():
    if SOLVER == "highs":
        return pulp.HiGHS(msg=0, gapRel=0)
    return pulp.PULP_CBC_CMD(msg=0, gapRel=0, options=["preprocess off"])


def _solver():
    return crear_solver()


def _arcos_dirigidos(inst: Instancia, red: str):
    """Cada arco no dirigido {i, j} se modela con dos variables x_ij y x_ji, cada una
    acotada por u_ij en (23)."""
    for i, j, u in inst.arcos_de(red):
        yield i, j, u
        yield j, i, u


def equipos_de(inst: Instancia, red: str):
    """Conjunto R^k de equipos de la red k, p. ej. ['agua-1']."""
    return [f"{red}-{r + 1}" for r in range(inst.equipos[red])]


# ---------------------------------------------------------------------------
# Demanda atendida sin disrupción, eta_ite (parámetro de (1))
# ---------------------------------------------------------------------------
def demanda_sin_disrupcion(inst: Instancia) -> dict:
    """eta_ite: flujo que llega a cada nodo de demanda con TODO operativo.
    Se obtiene resolviendo (19)-(23) maximizando la demanda ponderada atendida.
    No depende de t (la red es la misma en todos los periodos)."""
    if "eta_e" in inst.info:
        return inst.info["eta_e"]
    prob = pulp.LpProblem("sin_disrupcion", pulp.LpMaximize)
    x, eta = {}, {}
    for red in REDES:
        for i, j, u in _arcos_dirigidos(inst, red):
            x[i, j] = pulp.LpVariable(f"x_{i}_{j}", lowBound=0, upBound=u)       # (23), (42)
        for i in inst.nodos_de(red, "demanda"):
            eta[i] = pulp.LpVariable(f"eta_{i}", lowBound=0, upBound=inst.nodos[i]["d"])  # (22), (41)
    prob += pulp.lpSum(inst.w[i] * eta[i] for i in eta)
    for i, n in inst.nodos.items():
        sale = pulp.lpSum(v for (a, b), v in x.items() if a == i)
        entra = pulp.lpSum(v for (a, b), v in x.items() if b == i)
        if n["tipo"] == "oferta":
            prob += sale - entra <= n["S"]                                        # (19)
        elif n["tipo"] == "transito":
            prob += sale - entra == 0                                             # (20)
        else:
            prob += sale - entra == -eta[i]                                       # (21)
    prob.solve(_solver())
    assert pulp.LpStatus[prob.status] == "Optimal"
    inst.info["eta_e"] = {i: eta[i].value() for i in eta}
    return inst.info["eta_e"]


# ---------------------------------------------------------------------------
# Resultado
# ---------------------------------------------------------------------------
@dataclass
class ResultadoRRP:
    valor: float                    # sum_t zeta(t)  (función objetivo (2) del RRP)
    zeta: dict                      # t -> zeta(t)
    phi: dict                       # t -> phi(t) = 1 - zeta(t)  (sistema completo)
    phi_red: dict                   # red -> {t -> phi_k(t)}
    F: dict                         # nodo candidato -> F_i (dañado)
    calendario: list = field(default_factory=list)  # [{equipo, red, nodo, inicio, fin}]
    operativo: dict = field(default_factory=dict)   # nodo -> {t -> bool}  (alpha_i + beta_it)
    estado: dict = field(default_factory=dict)      # nodo -> {t -> texto}
    eta: dict = field(default_factory=dict)         # t -> {nodo demanda -> eta_it}
    flujo: dict = field(default_factory=dict)       # t -> {(i, j) -> flujo neto de i a j}


# ---------------------------------------------------------------------------
# Modelo RRP
# ---------------------------------------------------------------------------
def resolver_rrp(inst: Instancia, protegidos=(), atacados=(), detalle: bool = True,
                 desempate: bool = True) -> ResultadoRRP:
    """Resuelve el RRP para y (protegidos) y z (atacados) fijos.

    detalle   : si True, devuelve calendario, estados y flujos (para figuras y web).
    desempate : si True, entre todas las soluciones con el MISMO valor óptimo de (2) elige
                la que repara antes y mueve menos flujo (segunda resolución lexicográfica).
                No cambia el valor óptimo; sólo hace el calendario mostrado más natural,
                ya que (2) no obliga a reparar pronto un nodo cuya reparación no mejora
                el servicio.
    """
    Np = list(inst.candidatos)
    periodos = list(range(1, inst.T + 1))
    # M sólo necesita superar el máximo tiempo de reparación (texto tras (58)); usamos
    # T + 1, que además acota cualquier suma de alpha' en (30)-(32).
    M = inst.T + 1
    y = {i: int(i in protegidos) for i in Np}
    z = {i: int(i in atacados) for i in Np}
    eta_e = demanda_sin_disrupcion(inst)
    red_de = {i: n["red"] for i, n in inst.nodos.items()}

    prob = pulp.LpProblem("RRP", pulp.LpMinimize)

    # --- Variables -----------------------------------------------------------------
    F = {i: pulp.LpVariable(f"F_{i}", cat="Binary") for i in Np}                   # (44)
    alpha = {i: pulp.LpVariable(f"alpha_{i}", cat="Binary") for i in Np}           # (46)
    beta = {(i, t): pulp.LpVariable(f"beta_{i}_{t}", cat="Binary")
            for i in Np for t in periodos}                                         # (50)
    ap = {(i, r, t): pulp.LpVariable(f"ap_{i}_{r.replace('-', '_')}_{t}", cat="Binary")
          for i in Np for r in equipos_de(inst, red_de[i]) for t in periodos}      # (48)
    x, eta = {}, {}
    for t in periodos:
        for red in REDES:
            for i, j, u in _arcos_dirigidos(inst, red):
                x[i, j, t] = pulp.LpVariable(f"x_{i}_{j}_{t}", lowBound=0, upBound=u)   # (23), (42)
            for i in inst.nodos_de(red, "demanda"):
                eta[i, t] = pulp.LpVariable(f"eta_{i}_{t}", lowBound=0,
                                            upBound=inst.nodos[i]["d"])                # (22), (41)

    # --- Función objetivo (1)-(2) -------------------------------------------------------
    # zeta(t) = 1 - sum_i w_i eta_it / sum_i w_i eta_ite ; el denominador es constante.
    den = sum(inst.w[i] * eta_e[i] for i in eta_e)
    zeta_expr = {t: 1 - pulp.lpSum(inst.w[i] * eta[i, t] for i in eta_e) / den for t in periodos}
    objetivo = pulp.lpSum(zeta_expr.values())
    prob += objetivo

    # --- Estado de fallo y operatividad --------------------------------------------------
    for i in Np:
        # (10) y_i + (1 - z_i)(1 - y_i) = 1 - F_i, linealizada como (54)-(56):
        prob += y[i] + (1 - z[i]) + F[i] >= 1, f"c54_{i}"
        prob += F[i] <= z[i], f"c55_{i}"
        prob += y[i] <= 1 - F[i], f"c56_{i}"
        # (13)-(14): alpha_i = 1 - F_i  (operativo tras la disrupción si no está dañado)
        prob += alpha[i] <= 1 - F[i], f"c13_{i}"
        prob += alpha[i] + F[i] >= EPS, f"c14_{i}"
        for t in periodos:
            # (16): un nodo operativo no se "reactiva"
            prob += alpha[i] <= 1 - beta[i, t], f"c16_{i}_{t}"
        # (18): nada dañado funciona en t = 1 (hace falta al menos un periodo de reparación)
        prob += beta[i, 1] == 0, f"c18_{i}"

    # --- Conservación de flujo (19)-(21) ------------------------------------------------
    for t in periodos:
        for i, n in inst.nodos.items():
            red = n["red"]
            sale = pulp.lpSum(x[a, b, t] for a, b, _ in _arcos_dirigidos(inst, red) if a == i)
            entra = pulp.lpSum(x[a, b, t] for a, b, _ in _arcos_dirigidos(inst, red) if b == i)
            if n["tipo"] == "oferta":
                prob += sale - entra <= n["S"], f"c19_{i}_{t}"
            elif n["tipo"] == "transito":
                prob += sale - entra == 0, f"c20_{i}_{t}"
            else:
                prob += sale - entra == -eta[i, t], f"c21_{i}_{t}"

    # --- Flujo sólo por arcos con extremos (y padres) operativos: (25), (26), (40) -------
    padres = {}
    for hijo, padre in inst.dependencias:
        padres.setdefault(hijo, []).append(padre)
    for t in periodos:
        for red in REDES:
            for i, j, u in _arcos_dirigidos(inst, red):
                if i in Np:   # (25) extremo inicial candidato
                    prob += x[i, j, t] <= u * (alpha[i] + beta[i, t]), f"c25_{i}_{j}_{t}"
                if j in Np:   # (26) extremo final candidato
                    prob += x[i, j, t] <= u * (alpha[j] + beta[j, t]), f"c26_{i}_{j}_{t}"
                # (40) interdependencia: los padres (de otra red) de i o de j deben estar
                # operativos o reparados para que el arco lleve flujo
                for p in sorted(set(padres.get(i, []) + padres.get(j, []))):
                    prob += x[i, j, t] <= u * (alpha[p] + beta[p, t]), f"c40_{i}_{j}_{p}_{t}"

    # --- Reparación ----------------------------------------------------------------
    for i in Np:
        R = equipos_de(inst, red_de[i])
        trabajo = pulp.lpSum(ap[i, r, t] for r in R for t in periodos)
        # (31): trabajo total >= F_i / lambda_i (todo lo dañado se repara dentro de T)
        prob += trabajo >= F[i] * (1.0 / inst.lam[i]) - M * alpha[i], f"c31_{i}"
        # (32): trabajo total < F_i / lambda_i + 1. Como el trabajo es entero, equivale a
        #       trabajo <= ceil(F_i / lambda_i) = F_i * ceil(1 / lambda_i)  (F_i binaria)
        prob += trabajo <= inst.duracion(i) * F[i] + M * alpha[i], f"c32_{i}"
        for r in R:
            for t in periodos[:-1]:
                # (30): sin interrupciones. Si el equipo r EMPIEZA en t+1 a trabajar en i
                # (alpha'_{i,t+1} - alpha'_{it} = 1), no puede haber trabajado antes en i.
                prob += (pulp.lpSum(ap[i, r, s] for s in periodos if s <= t)
                         <= M * (1 - (ap[i, r, t + 1] - ap[i, r, t]))), f"c30_{i}_{r}_{t}"
            for t in periodos:
                # (36): si el equipo r trabaja en i, ningún otro equipo lo hace nunca
                otros = [s for s in R if s != r]
                if otros:
                    prob += (pulp.lpSum(ap[i, s, tt] for s in otros for tt in periodos)
                             <= M * (1 - ap[i, r, t])), f"c36_{i}_{r}_{t}"
                # Refuerzo (no está en el artículo, no cambia el óptimo): los equipos
                # sólo trabajan sobre nodos dañados, alpha'_irt <= F_i.
                prob += ap[i, r, t] <= F[i], f"cF_{i}_{r}_{t}"
        for t in periodos:
            # (38): como mucho un equipo trabaja en i en cada periodo
            prob += pulp.lpSum(ap[i, r, t] for r in R) <= 1, f"c38_{i}_{t}"
            # (58) = (34) linealizada: i sólo se reactiva en t si el trabajo acumulado
            # hasta t-1 ya alcanza F_i / lambda_i (vuelve a funcionar el periodo siguiente
            # al de terminar la reparación)
            if t >= 2:
                hecho = pulp.lpSum(ap[i, r, s] for r in R for s in periodos if s <= t - 1)
                prob += (beta[i, t] <= 1 - (F[i] * (1.0 / inst.lam[i]) - hecho) * (1.0 / M)), \
                    f"c58_{i}_{t}"
    # (39): cada equipo trabaja en un solo componente por periodo
    for red in REDES:
        Nk = [i for i in Np if red_de[i] == red]
        for r in equipos_de(inst, red):
            for t in periodos:
                prob += pulp.lpSum(ap[i, r, t] for i in Nk) <= 1, f"c39_{r}_{t}"

    # --- Resolver --------------------------------------------------------------------
    prob.solve(_solver())
    estado = pulp.LpStatus[prob.status]
    if estado != "Optimal":
        raise RuntimeError(f"RRP no óptimo ({estado}) para y={protegidos}, z={atacados}")
    if desempate:
        # Segunda etapa lexicográfica: se fija la demanda atendida eta_it de la solución
        # óptima (luego zeta(t) no cambia) y, entre esas soluciones, se repara lo antes
        # posible y con el mínimo flujo total (evita circulaciones inútiles).
        foto = {v.name: v.value() for v in prob.variables()}
        for k, var in eta.items():
            var.lowBound = max(0.0, (var.value() or 0.0) - 1e-9)
        prob.setObjective(pulp.lpSum(t * var for (i, r, t), var in ap.items())
                          + 1e-5 * pulp.lpSum(x.values()))
        prob.solve(_solver())
        if pulp.LpStatus[prob.status] != "Optimal":
            # Problema numérico del solver: nos quedamos con la solución de la 1.ª etapa
            for v in prob.variables():
                v.varValue = foto[v.name]

    return _extraer(inst, periodos, eta_e, F, alpha, ap, x, eta, detalle)


def _v(var):
    return var.value() or 0.0


def _extraer(inst, periodos, eta_e, F, alpha, ap, x, eta, detalle) -> ResultadoRRP:
    den_red = {red: sum(inst.w[i] * eta_e[i] for i in inst.nodos_de(red, "demanda")) for red in REDES}
    den = sum(den_red.values())
    zeta, phi, phi_red = {}, {}, {red: {} for red in REDES}
    for t in periodos:
        num_red = {red: sum(inst.w[i] * _v(eta[i, t]) for i in inst.nodos_de(red, "demanda"))
                   for red in REDES}
        zeta[t] = 1 - sum(num_red.values()) / den
        phi[t] = 1 - zeta[t]
        for red in REDES:
            phi_red[red][t] = num_red[red] / den_red[red]
    Fv = {i: int(round(_v(F[i]))) for i in inst.candidatos}
    res = ResultadoRRP(valor=sum(zeta.values()), zeta=zeta, phi=phi, phi_red=phi_red, F=Fv)
    if not detalle:
        return res

    # Calendario: periodos en que cada equipo trabaja en cada nodo
    trabajo = {}
    for (i, r, t), var in ap.items():
        if _v(var) > 0.5:
            trabajo.setdefault((i, r), []).append(t)
    fin_de = {}
    for (i, r), ts in sorted(trabajo.items(), key=lambda kv: min(kv[1])):
        assert ts == list(range(min(ts), max(ts) + 1)), "reparación interrumpida: viola (30)"
        res.calendario.append(dict(equipo=r, red=inst.nodos[i]["red"], nodo=i,
                                   inicio=min(ts), fin=max(ts)))
        fin_de[i] = max(ts)

    # Operatividad alpha_i + beta_it. beta se reconstruye desde el calendario (el valor
    # máximo que permite (58)): reparado en t si terminó en un periodo <= t-1.
    for i in inst.nodos:
        res.operativo[i] = {}
        for t in periodos:
            if i not in inst.candidatos or Fv[i] == 0:
                res.operativo[i][t] = True
            else:
                res.operativo[i][t] = i in fin_de and fin_de[i] <= t - 1
    padres = {}
    for hijo, padre in inst.dependencias:
        padres.setdefault(hijo, []).append(padre)
    reparando = {(c["nodo"], t) for c in res.calendario for t in range(c["inicio"], c["fin"] + 1)}
    for i in inst.nodos:
        res.estado[i] = {}
        for t in periodos:
            if i in inst.candidatos and Fv[i] == 1 and not res.operativo[i][t]:
                e = "en_reparacion" if (i, t) in reparando else "danado"
            elif any(not res.operativo[p][t] for p in padres.get(i, [])):
                e = "cascada"          # operativo él mismo, pero su padre está caído (40)
            elif i in inst.candidatos and Fv[i] == 1:
                e = "reparado"
            else:
                e = "operativo"
            res.estado[i][t] = e

    for t in periodos:
        res.eta[t] = {i: _v(eta[i, t]) for i in eta_e}
        res.flujo[t] = {}
        for i, j, _ in inst.arcos:
            neto = _v(x[i, j, t]) - _v(x[j, i, t])
            res.flujo[t][(i, j)] = round(neto, 6)
    return res


def describir(inst: Instancia, res: ResultadoRRP) -> str:
    """Resumen legible de una solución del RRP."""
    lineas = [f"Dañados F_i = 1: {[i for i, f in res.F.items() if f]}",
              f"Valor objetivo sum_t zeta(t) = {res.valor:.4f}", "Calendario de reparación:"]
    for c in res.calendario:
        lineas.append(f"  {c['equipo']:15s} repara {c['nodo']} en t = {c['inicio']}..{c['fin']} "
                      f"(duración {c['fin'] - c['inicio'] + 1} = ceil(1/{inst.lam[c['nodo']]})) "
                      f"-> operativo desde t = {c['fin'] + 1}")
    lineas.append("  t  " + "  ".join(f"phi_{r[:4]}" for r in REDES) + "  phi_total  zeta")
    for t in res.phi:
        lineas.append(f" {t:2d}  " + "  ".join(f"{res.phi_red[r][t]:9.3f}" for r in REDES)
                      + f"  {res.phi[t]:9.3f}  {res.zeta[t]:.3f}")
    return "\n".join(lineas)
