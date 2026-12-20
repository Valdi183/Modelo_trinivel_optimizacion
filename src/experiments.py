"""
Experimentos que reproducen, a pequeña escala, los análisis de la sección 5.3 del artículo:

    - Escenario base: solución óptima, orden de reparación y trayectorias phi(t) (Figura 4)
      e iteraciones del algoritmo (Tabla 6).
    - Rejilla de presupuestos B_P x B_I: decisiones (Tabla 7), valor óptimo (Tabla 8,
      Figura 5), rendimiento en t = 1 (Tabla 9) y trayectorias (Figura 6).
    - Binivel frente a trinivel (Tabla 10).
    - Comprobación numérica de la monotonía (justifica usar sólo planes maximales).
    - Variante con la dependencia opcional agua <- electricidad.

Salidas: figures/*.png, tablas/*.csv y docs/data/results.json (para la web).

Uso:  python src/experiments.py
"""

from __future__ import annotations

import csv
import itertools
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import figuras  # noqa: E402
from instance import REDES, crear_instancia  # noqa: E402
import rrp  # noqa: E402
from rrp import demanda_sin_disrupcion, equipos_de, resolver_rrp  # noqa: E402
from trilevel import (EvaluadorRRP, peor_ataque, resolver_descomposicion,  # noqa: E402
                      resolver_enumeracion)

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIR_FIG = os.path.join(RAIZ, "figures")
DIR_TAB = os.path.join(RAIZ, "tablas")
RUTA_JSON = os.path.join(RAIZ, "docs", "data", "results.json")

# Rejilla de presupuestos como la del artículo (Tablas 7-9). CP <= 40 y CI <= 70, así que
# cada escalón garantiza poder proteger / atacar un nodo más.
B_P_REJILLA = [0, 40, 80, 120, 160]
B_I_REJILLA = [70, 140, 210, 280]
BASE = (80, 140)


def _txt(nodos):
    return "{" + ", ".join(sorted(nodos)) + "}" if nodos else "{-}"


def _csv(nombre, cabecera, filas):
    os.makedirs(DIR_TAB, exist_ok=True)
    with open(os.path.join(DIR_TAB, nombre), "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(cabecera)
        w.writerows(filas)


# ---------------------------------------------------------------------------
# Serialización para la web
# ---------------------------------------------------------------------------
def instancia_a_json(inst):
    eta_e = demanda_sin_disrupcion(inst)
    return dict(
        nodos=[dict(id=i, red=n["red"], tipo=n["tipo"], nombre=n["nombre"], S=n["S"], d=n["d"],
                    x=n["pos"][0], y=n["pos"][1], candidato=i in inst.candidatos,
                    grado=inst.grado(i),
                    CP=inst.CP.get(i), CI=inst.CI.get(i), lam=inst.lam.get(i),
                    duracion=inst.duracion(i) if i in inst.candidatos else None,
                    w=inst.w.get(i), eta_e=eta_e.get(i))
               for i, n in inst.nodos.items()],
        arcos=[dict(i=i, j=j, u=u, red=inst.nodos[i]["red"]) for i, j, u in inst.arcos],
        dependencias=[dict(hijo=h, padre=p) for h, p in inst.dependencias],
        candidatos=inst.candidatos, T=inst.T, semilla=inst.semilla,
        equipos={r: equipos_de(inst, r) for r in REDES}, W=len(inst.candidatos) + 1,
    )


def escenario_a_json(inst, B_P, B_I, sol_enum, sol_desc, res):
    T = inst.T
    ts = list(range(1, T + 1))
    cascada_t1 = [i for i in inst.nodos if res.estado[i][1] == "cascada"]
    return dict(
        B_P=B_P, B_I=B_I,
        protegidos=sorted(sol_enum.protegidos), atacados=sorted(sol_enum.atacados),
        coste_proteccion=sum(inst.CP[i] for i in sol_enum.protegidos),
        coste_ataque=sum(inst.CI[i] for i in sol_enum.atacados),
        valor=round(sol_enum.valor, 6),
        valor_descomposicion=round(sol_desc.valor, 6),
        protegidos_descomposicion=sorted(sol_desc.protegidos),
        atacados_descomposicion=sorted(sol_desc.atacados),
        cascada_t1=cascada_t1,
        calendario=res.calendario,
        estado={i: [res.estado[i][t] for t in ts] for i in inst.nodos},
        phi=dict(total=[round(res.phi[t], 6) for t in ts],
                 **{r: [round(res.phi_red[r][t], 6) for t in ts] for r in REDES}),
        zeta=[round(res.zeta[t], 6) for t in ts],
        servicio={i: [round(res.eta[t][i] / inst.nodos[i]["d"], 4) for t in ts]
                  for i in res.eta[1]},
        flujo=[{f"{i}-{j}": round(v, 3) for (i, j), v in res.flujo[t].items() if abs(v) > 1e-6}
               for t in ts],
        iteraciones=sol_desc.iteraciones,
        estadisticas=dict(n_planes_proteccion=sol_enum.info.get("n_planes_proteccion"),
                          rrp_enumeracion=sol_enum.n_rrp, rrp_descomposicion=sol_desc.n_rrp,
                          iteraciones_descomposicion=len(sol_desc.iteraciones),
                          segundos_enumeracion=round(sol_enum.segundos, 2),
                          segundos_descomposicion=round(sol_desc.segundos, 2)),
    )


# ---------------------------------------------------------------------------
# Experimentos
# ---------------------------------------------------------------------------
def rejilla(inst, ev, log=print):
    """Resuelve todos los escenarios con ambos métodos y comprueba que coinciden."""
    escenarios = {}
    for B_P in B_P_REJILLA:
        for B_I in B_I_REJILLA:
            # Primero la descomposición (así su nº de RRP no se beneficia de la caché
            # que llenaría la enumeración del mismo escenario)
            d = resolver_descomposicion(inst, B_P, B_I, ev)
            e = resolver_enumeracion(inst, B_P, B_I, ev)
            assert abs(e.valor - d.valor) < 1e-6, (B_P, B_I, e.valor, d.valor)
            res = resolver_rrp(inst, e.protegidos, e.atacados)      # detalle para la web
            assert abs(res.valor - e.valor) < 1e-6
            escenarios[B_P, B_I] = (e, d, res)
            log(f"  B_P={B_P:3d} B_I={B_I:3d}  valor={e.valor:.4f}  Y={_txt(e.protegidos)} "
                f"Z={_txt(e.atacados)}  iter={len(d.iteraciones)}")
    return escenarios


def comparacion_binivel(inst, ev):
    """Tabla 10. Para cada B_I:
    (a) sin protección: peor ataque Z0 del modelo binivel (B_P = 0);
    (b) se protegen los nodos de Z0 (B_P = coste de protegerlos) y se recalcula el peor ataque;
    (c) protección óptima trinivel con ese mismo B_P."""
    filas = []
    for B_I in B_I_REJILLA:
        Z0, v0 = peor_ataque(inst, ev, frozenset(), B_I)
        B_P = sum(inst.CP[i] for i in Z0)
        Z1, v1 = peor_ataque(inst, ev, Z0, B_I)
        tri = resolver_enumeracion(inst, B_P, B_I, ev)
        filas.append(dict(B_I=B_I, B_P=B_P, ataque_sin_proteccion=sorted(Z0),
                          valor_sin_proteccion=round(v0, 6),
                          proteccion_binivel=sorted(Z0), ataque_binivel=sorted(Z1),
                          valor_binivel=round(v1, 6),
                          proteccion_trinivel=sorted(tri.protegidos),
                          ataque_trinivel=sorted(tri.atacados), valor_trinivel=round(tri.valor, 6)))
    return filas


def comprobar_monotonia(inst, ev):
    """Si P ⊆ P' entonces peor(P') <= peor(P). Se comprueba para TODOS los subconjuntos P de
    N' y todo P' = P ∪ {j} (por transitividad basta con añadir un nodo cada vez).
    También la monotonía del RRP en el conjunto dañado D (atacar más nunca mejora)."""
    Np = inst.candidatos
    subconjuntos = [frozenset(S) for k in range(len(Np) + 1) for S in itertools.combinations(Np, k)]
    filas = []
    # Monotonía del RRP respecto a los nodos dañados
    viol, pares, holgura = 0, 0, float("inf")
    for D in subconjuntos:
        for j in Np:
            if j not in D:
                pares += 1
                dif = ev.valor((), D | {j}) - ev.valor((), D)
                holgura = min(holgura, dif)
                viol += dif < -1e-6
    filas.append(dict(comprobacion="RRP(D ∪ {j}) >= RRP(D)", B_I="-", pares=pares,
                      violaciones=viol, minima_diferencia=round(holgura, 6) + 0.0))
    # Monotonía del peor caso respecto a la protección
    for B_I in B_I_REJILLA:
        peor = {P: peor_ataque(inst, ev, P, B_I)[1] for P in subconjuntos}
        viol, pares, holgura = 0, 0, float("inf")
        for P in subconjuntos:
            for j in Np:
                if j not in P:
                    pares += 1
                    dif = peor[P] - peor[P | {j}]
                    holgura = min(holgura, dif)
                    viol += dif < -1e-6
        filas.append(dict(comprobacion="peor(P) >= peor(P ∪ {j})", B_I=B_I, pares=pares,
                          violaciones=viol, minima_diferencia=round(holgura, 6) + 0.0))
    return filas


def ejecutar_variante(nombre, inst, log=print):
    log(f"\n=== Variante: {nombre} (dependencias {inst.dependencias}) ===")
    ev = EvaluadorRRP(inst)
    t0 = time.perf_counter()
    esc = rejilla(inst, ev, log)
    comp = comparacion_binivel(inst, ev)
    log(f"  rejilla + binivel: {time.perf_counter() - t0:.1f} s, RRP distintos resueltos: "
        f"{ev.n_resueltos}")
    return ev, esc, comp


def main(log=print):
    t_inicio = time.perf_counter()
    os.makedirs(DIR_FIG, exist_ok=True)
    os.makedirs(os.path.dirname(RUTA_JSON), exist_ok=True)

    variantes = {
        "base": crear_instancia(),
        "dependencia_opcional": crear_instancia(dependencia_agua_de_electricidad=True),
    }
    salida = dict(
        meta=dict(
            titulo="Protección–interdicción–restauración en redes interdependientes",
            articulo=("Ghorbani-Renani, N., González, A. D., Barker, K., & Morshedlou, N. (2020). "
                      "Protection-interdiction-restoration: Tri-level optimization for enhancing "
                      "interdependent network resilience. Reliability Engineering & System "
                      "Safety, 199, 106907."),
            B_P=B_P_REJILLA, B_I=B_I_REJILLA, base=dict(B_P=BASE[0], B_I=BASE[1]),
            solver=rrp.SOLVER,
            redes=list(REDES)),
        variantes={},
    )
    resultados = {}
    for nombre, inst in variantes.items():
        ev, esc, comp = ejecutar_variante(nombre, inst, log)
        resultados[nombre] = (inst, ev, esc, comp)
        salida["variantes"][nombre] = dict(
            instancia=instancia_a_json(inst),
            escenarios=[escenario_a_json(inst, bp, bi, *esc[bp, bi]) for bp, bi in esc],
            comparacion_binivel=comp,
        )

    inst, ev, esc, comp = resultados["base"]
    log("\nComprobando monotonía (todos los subconjuntos de N')...")
    mono = comprobar_monotonia(inst, ev)
    salida["variantes"]["base"]["monotonia"] = mono
    for f in mono:
        log(f"  {f['comprobacion']:28s} B_I={f['B_I']!s:4s} pares={f['pares']:5d} "
            f"violaciones={f['violaciones']}")

    with open(RUTA_JSON, "w", encoding="utf-8") as fh:
        json.dump(salida, fh, ensure_ascii=False, separators=(",", ":"))
    log(f"\nEscrito {os.path.relpath(RUTA_JSON, RAIZ)} "
        f"({os.path.getsize(RUTA_JSON) / 1024:.0f} KB)")

    escribir_tablas(resultados, mono)
    escribir_figuras(resultados)
    log(f"Tiempo total: {time.perf_counter() - t_inicio:.1f} s")
    return salida


# ---------------------------------------------------------------------------
# Tablas CSV
# ---------------------------------------------------------------------------
def escribir_tablas(resultados, mono):
    inst, ev, esc, comp = resultados["base"]
    T = inst.T
    e, d, res = esc[BASE]

    # Tabla 6: iteraciones del algoritmo en el escenario base
    _csv("tabla6_iteraciones_base.csv",
         ["paso", "protegidos", "atacados (efectivos)", "valor RRP", "cota superior",
          "iteraciones Alg. 2"],
         [[it["paso"], _txt(it["protegidos"]) if it["protegidos"] is not None else "RPP infactible",
           _txt(it["atacados"]) if it["atacados"] is not None else "-",
           "" if it["valor"] is None else f"{it['valor']:.4f}", f"{it['cota_superior']:.4f}",
           it["iter_interdiccion"]] for it in d.iteraciones])

    # Escenario base: trayectorias y calendario
    _csv("base_trayectorias.csv", ["t"] + [f"phi_{r}" for r in REDES] + ["phi_total", "zeta"],
         [[t] + [f"{res.phi_red[r][t]:.4f}" for r in REDES] + [f"{res.phi[t]:.4f}",
                                                                f"{res.zeta[t]:.4f}"]
          for t in range(1, T + 1)])
    _csv("base_calendario.csv", ["equipo", "red", "nodo", "inicio", "fin", "operativo desde"],
         [[c["equipo"], c["red"], c["nodo"], c["inicio"], c["fin"], c["fin"] + 1]
          for c in res.calendario])

    for nombre, (inst_v, ev_v, esc_v, comp_v) in resultados.items():
        suf = "" if nombre == "base" else "_dependencia_opcional"
        # Tabla 7: decisiones
        _csv(f"tabla7_decisiones{suf}.csv", ["B_P", "B_I", "protegidos", "atacados", "valor"],
             [[bp, bi, _txt(esc_v[bp, bi][0].protegidos), _txt(esc_v[bp, bi][0].atacados),
               f"{esc_v[bp, bi][0].valor:.4f}"] for bp, bi in esc_v])
        # Tabla 8: valor óptimo ; Tabla 9: rendimiento en t = 1
        _csv(f"tabla8_valor_objetivo{suf}.csv", ["B_P \\ B_I"] + B_I_REJILLA,
             [[bp] + [f"{esc_v[bp, bi][0].valor:.3f}" for bi in B_I_REJILLA] for bp in B_P_REJILLA])
        _csv(f"tabla9_rendimiento_t1{suf}.csv", ["B_P \\ B_I"] + B_I_REJILLA,
             [[bp] + [f"{esc_v[bp, bi][2].phi[1]:.3f}" for bi in B_I_REJILLA] for bp in B_P_REJILLA])
        # Tabla 10
        _csv(f"tabla10_binivel_trinivel{suf}.csv",
             ["B_I", "B_P", "valor sin protección", "protección binivel", "valor binivel",
              "protección trinivel", "valor trinivel"],
             [[f["B_I"], f["B_P"], f"{f['valor_sin_proteccion']:.3f}",
               _txt(f["proteccion_binivel"]), f"{f['valor_binivel']:.3f}",
               _txt(f["proteccion_trinivel"]), f"{f['valor_trinivel']:.3f}"] for f in comp_v])
        # Comparación de métodos
        _csv(f"comparacion_metodos{suf}.csv",
             ["B_P", "B_I", "valor enumeración", "valor descomposición", "iteraciones Alg. 1",
              "RRP nuevos (descomp.)", "RRP nuevos (enum.)", "planes de protección maximales"],
             [[bp, bi, f"{e_.valor:.4f}", f"{d_.valor:.4f}", len(d_.iteraciones), d_.n_rrp,
               e_.n_rrp, e_.info["n_planes_proteccion"]] for (bp, bi), (e_, d_, _) in esc_v.items()])

    _csv("monotonia.csv", ["comprobación", "B_I", "pares comprobados", "violaciones",
                           "mínima diferencia"],
         [[f["comprobacion"], f["B_I"], f["pares"], f["violaciones"], f["minima_diferencia"]]
          for f in mono])

    esc_dep = resultados["dependencia_opcional"][2]
    _csv("dependencia_opcional.csv",
         ["B_P", "B_I", "valor sin dependencia", "valor con A4 <- E4", "protegidos (con)",
          "atacados (con)"],
         [[bp, bi, f"{esc[bp, bi][0].valor:.4f}", f"{esc_dep[bp, bi][0].valor:.4f}",
           _txt(esc_dep[bp, bi][0].protegidos), _txt(esc_dep[bp, bi][0].atacados)]
          for bp, bi in esc])


# ---------------------------------------------------------------------------
# Figuras
# ---------------------------------------------------------------------------
def escribir_figuras(resultados):
    inst, ev, esc, comp = resultados["base"]
    figuras.dibujar_instancia(inst, os.path.join(DIR_FIG, "instancia.png"))

    e, d, res = esc[BASE]
    cascada = [i for i in inst.nodos if res.estado[i][1] == "cascada"]
    figuras.dibujar_instancia(
        inst, os.path.join(DIR_FIG, "fig_solucion_base.png"), mostrar_dep_opcional=False,
        protegidos=e.protegidos, atacados=e.atacados, cascada=cascada,
        titulo=f"Solución óptima del escenario base (B_P = {BASE[0]}, B_I = {BASE[1]}): "
               f"Σζ(t) = {e.valor:.3f}")
    figuras.dibujar_restauracion(
        inst, res, f"Escenario base (B_P = {BASE[0]}, B_I = {BASE[1]}): protegidos "
                   f"{_txt(e.protegidos)}, atacados {_txt(e.atacados)}",
        os.path.join(DIR_FIG, "fig4_trayectorias_base.png"))

    valor = {k: v[0].valor for k, v in esc.items()}
    phi1 = {k: v[2].phi[1] for k, v in esc.items()}
    phis = {k: [v[2].phi[t] for t in range(1, inst.T + 1)] for k, v in esc.items()}
    figuras.dibujar_valor_presupuestos(B_P_REJILLA, B_I_REJILLA, valor,
                                       os.path.join(DIR_FIG, "fig5_valor_presupuestos.png"))
    figuras.dibujar_mapa_calor(B_P_REJILLA, B_I_REJILLA, valor,
                               "Valor óptimo Σζ(t) por escenario (Tabla 8)", "Σ ζ(t)",
                               os.path.join(DIR_FIG, "tabla8_mapa_calor.png"))
    figuras.dibujar_mapa_calor(B_P_REJILLA, B_I_REJILLA, phi1,
                               "Rendimiento del sistema en t = 1 (Tabla 9)", "φ(1)",
                               os.path.join(DIR_FIG, "tabla9_mapa_calor.png"), invertir=True)
    figuras.dibujar_trayectorias_presupuestos(B_P_REJILLA, B_I_REJILLA, phis, inst.T,
                                              os.path.join(DIR_FIG, "fig6_trayectorias_presupuestos.png"))
    figuras.dibujar_binivel_trinivel(comp, os.path.join(DIR_FIG, "tabla10_binivel_trinivel.png"))

    inst_d, _, esc_d, _ = resultados["dependencia_opcional"]
    valor_d = {k: v[0].valor for k, v in esc_d.items()}
    figuras.dibujar_mapa_calor(B_P_REJILLA, B_I_REJILLA, valor_d,
                               "Valor óptimo con la dependencia A4 ← E4", "Σ ζ(t)",
                               os.path.join(DIR_FIG, "tabla8_mapa_calor_dependencia.png"))


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--solver", choices=["cbc", "highs"], default=rrp.SOLVER,
                    help="solver MILP (por defecto CBC sin preprocesado)")
    rrp.configurar_solver(ap.parse_args().solver)
    print(f"Solver: {rrp.SOLVER}")
    main()
