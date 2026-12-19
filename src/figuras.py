"""Figuras (matplotlib) del proyecto. Textos en español."""

from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import FancyArrowPatch

# Colores por red (paleta categórica validada: azul / naranja)
COLOR_RED = {"agua": "#257de0", "electricidad": "#f47230"}
TEXTO = "#191919"
TEXTO_2 = "#666666"
MARCADOR = {"oferta": "s", "transito": "D", "demanda": "o"}


COLOR_TOTAL = "#444444"


def dibujar_restauracion(inst, res, titulo, ruta=None):
    """Arriba: rendimiento phi_k(t) por red y total (como la Figura 4 del artículo), con
    t = 0 el estado previo a la disrupción. Abajo: diagrama de Gantt de los equipos."""
    from instance import REDES

    fig, (ax, axg) = plt.subplots(2, 1, figsize=(8.5, 6.2), sharex=True,
                                  gridspec_kw=dict(height_ratios=[3, 1.3], hspace=0.12))
    ts = [0] + list(res.phi)
    for red in REDES:
        ax.plot(ts, [1.0] + [res.phi_red[red][t] for t in res.phi], color=COLOR_RED[red],
                lw=2, marker="o", ms=5, label=f"φ {red}")
    ax.plot(ts, [1.0] + list(res.phi.values()), color=COLOR_TOTAL, lw=2, ls="--",
            marker="s", ms=4, label="φ total (ponderado)")
    # Pérdida: una barra de altura zeta(t) por periodo t = 1..T, colgando de 1. La suma de
    # las alturas es exactamente la función objetivo (2).
    ax.bar(list(res.zeta), list(res.zeta.values()), bottom=[1 - v for v in res.zeta.values()],
           width=0.9, color=COLOR_TOTAL, alpha=0.10, zorder=0,
           label=f"pérdida ζ(t); Σζ(t) = {res.valor:.3f}")
    ax.set_ylabel("Rendimiento φ(t) = 1 − ζ(t)")
    ax.set_ylim(-0.03, 1.05)
    ax.grid(axis="y", color="#e5e5e5")
    ax.spines[["top", "right"]].set_visible(False)
    ax.legend(loc="lower right", fontsize=8.5, frameon=False)
    ax.set_title(titulo, fontsize=11)

    filas = sorted({c["equipo"] for c in res.calendario}) or ["(sin reparaciones)"]
    for c in res.calendario:
        fila = filas.index(c["equipo"])
        axg.barh(fila, c["fin"] - c["inicio"] + 1, left=c["inicio"] - 0.5, height=0.55,
                 color=COLOR_RED[c["red"]], edgecolor="white", linewidth=2)
        axg.text((c["inicio"] + c["fin"]) / 2, fila, c["nodo"], ha="center", va="center",
                 color="white", fontsize=9, fontweight="bold")
    axg.set_yticks(range(len(filas)), [f"Equipo {f}" for f in filas], fontsize=8.5)
    axg.set_ylim(-0.6, len(filas) - 0.4)
    axg.invert_yaxis()
    axg.set_xlabel("Periodo t")
    axg.set_xticks(ts)
    axg.set_xlim(-0.3, inst.T + 0.6)
    axg.grid(axis="x", color="#e5e5e5")
    axg.spines[["top", "right"]].set_visible(False)
    fig.align_ylabels()
    if ruta:
        fig.savefig(ruta, dpi=160, bbox_inches="tight")
    plt.close(fig)


COLOR_PROTEGIDO = "#0aac23"   # estado "good"
COLOR_ATAQUE = "#dc3c3d"      # estado "critical"
COLOR_CASCADA = "#9c9c9c"


def dibujar_instancia(inst, ruta=None, mostrar_dep_opcional=True, ax=None,
                      protegidos=(), atacados=(), cascada=(), titulo=None):
    """Dibuja las dos redes, sus capacidades u_ij, los candidatos N' y las dependencias Psi.
    Opcionalmente marca nodos protegidos (anillo verde), atacados (aspa roja) y caídos por
    cascada (relleno gris)."""
    from instance import _DEP_AGUA_DEPENDE_ELEC

    propio = ax is None
    if propio:
        fig, ax = plt.subplots(figsize=(11, 5.2))
    pos = {i: n["pos"] for i, n in inst.nodos.items()}

    # Arcos con su capacidad
    for i, j, u in inst.arcos:
        (x1, y1), (x2, y2) = pos[i], pos[j]
        ax.plot([x1, x2], [y1, y2], color=COLOR_RED[inst.nodos[i]["red"]],
                lw=2, alpha=0.45, zorder=1)
        ax.text((x1 + x2) / 2, (y1 + y2) / 2, str(u), fontsize=7.5, color=TEXTO_2,
                ha="center", va="center", zorder=2,
                bbox=dict(boxstyle="round,pad=0.12", fc="white", ec="none"))

    # Dependencias (flecha discontinua del padre al hijo)
    deps = [(h, p, False) for h, p in inst.dependencias]
    if mostrar_dep_opcional:
        deps += [(h, p, True) for h, p in _DEP_AGUA_DEPENDE_ELEC
                 if (h, p) not in inst.dependencias]
    for hijo, padre, opcional in deps:
        flecha = FancyArrowPatch(pos[padre], pos[hijo], arrowstyle="-|>", mutation_scale=14,
                                 # curva por arriba en la mitad superior, por abajo en la inferior
                                 connectionstyle="arc3,rad=%.2f" % (
                                     (-0.22 if pos[padre][1] >= 2 else 0.18)
                                     * (1 if pos[hijo][0] > pos[padre][0] else -1)),
                                 lw=1.4,
                                 linestyle=(0, (2, 2)) if opcional else (0, (5, 3)),
                                 color="#9c9c9c" if opcional else "#444444",
                                 shrinkA=13, shrinkB=13, zorder=3)
        ax.add_patch(flecha)

    # Nodos
    for i, n in inst.nodos.items():
        cand = i in inst.candidatos
        if i in protegidos:   # anillo verde = protegido (y_i = 1)
            ax.scatter(*pos[i], s=1250, marker=MARCADOR[n["tipo"]], color="none",
                       edgecolors=COLOR_PROTEGIDO, linewidths=3.2, zorder=3.5)
        relleno = COLOR_CASCADA if i in cascada else COLOR_RED[n["red"]]
        ax.scatter(*pos[i], s=520, marker=MARCADOR[n["tipo"]], color=relleno,
                   edgecolors=TEXTO if cand else "white", linewidths=2.6 if cand else 1.5,
                   zorder=4)
        if i in atacados:     # aspa roja = atacado (z_i = 1)
            ax.scatter(pos[i][0] + 0.22, pos[i][1] + 0.22, s=260, marker="X",
                       color=COLOR_ATAQUE, edgecolors="white", linewidths=1.2, zorder=6)
        ax.text(*pos[i], i, color="white", fontsize=8.5, fontweight="bold",
                ha="center", va="center", zorder=5)
        extra = f"S={n['S']}" if n["tipo"] == "oferta" else (f"d={n['d']}" if n["tipo"] == "demanda" else "")
        dx = -0.32 if n["tipo"] == "oferta" else (0.32 if n["tipo"] == "demanda" else 0)
        dy = 0 if n["tipo"] != "transito" else -0.42
        ha = "right" if dx < 0 else ("left" if dx > 0 else "center")
        ax.text(pos[i][0] + dx, pos[i][1] + dy, f"{n['nombre']}\n{extra}".strip(),
                fontsize=7.5, color=TEXTO, ha=ha, va="center", zorder=5)

    ax.text(1.5, 4.35, "Red de agua", color=TEXTO, fontsize=12, ha="center", fontweight="bold")
    ax.text(9.0, 4.35, "Red eléctrica", color=TEXTO, fontsize=12, ha="center", fontweight="bold")

    leyenda = [
        Line2D([], [], marker="s", ls="", color="#9c9c9c", ms=10, label="Oferta (S)"),
        Line2D([], [], marker="D", ls="", color="#9c9c9c", ms=9, label="Tránsito"),
        Line2D([], [], marker="o", ls="", color="#9c9c9c", ms=10, label="Demanda (d)"),
        Line2D([], [], marker="o", ls="", mfc="white", mec=TEXTO, mew=2.4, ms=10,
               label="Candidato N' (contorno negro)"),
        Line2D([], [], color="#444444", ls=(0, (5, 3)), label="Dependencia Ψ (padre → hijo)"),
    ]
    if protegidos:
        leyenda.append(Line2D([], [], marker="o", ls="", mfc="none", mec=COLOR_PROTEGIDO,
                              mew=3, ms=13, label="Protegido (y = 1)"))
    if atacados:
        leyenda.append(Line2D([], [], marker="X", ls="", color=COLOR_ATAQUE, ms=10,
                              label="Atacado (z = 1)"))
    if cascada:
        leyenda.append(Line2D([], [], marker="o", ls="", color=COLOR_CASCADA, ms=10,
                              label="Caído por cascada en t = 1 (40)"))
    if mostrar_dep_opcional:
        leyenda.append(Line2D([], [], color="#9c9c9c", ls=(0, (2, 2)),
                              label="Dependencia opcional (agua ← electricidad)"))
    ax.legend(handles=leyenda, loc="lower center", bbox_to_anchor=(0.5, -0.2), ncol=3,
              fontsize=8, frameon=False)
    ax.set_xlim(-1.9, 12.6)
    ax.set_ylim(-0.7, 4.7)
    ax.set_aspect("equal")
    ax.axis("off")
    ax.set_title(titulo or ("Instancia: redes interdependientes de agua y electricidad "
                            "(los números de los arcos son capacidades u_ij)"),
                 fontsize=10.5, color=TEXTO)
    if propio:
        fig.tight_layout()
        if ruta:
            fig.savefig(ruta, dpi=160, bbox_inches="tight")
        plt.close(fig)
    return ax


# ---------------------------------------------------------------------------
# Figuras de los experimentos (rejilla de presupuestos y comparación binivel/trinivel)
# ---------------------------------------------------------------------------
# Rampa secuencial azul (100 -> 700); para series ordinales se empieza en el paso 250
RAMPA_AZUL = ["#cce3fd", "#b6d5f8", "#9dc8f7", "#84b9f3", "#6aabf1", "#519ced", "#338ced",
              "#257de0", "#2370cd", "#1b64be", "#1757ac", "#0f4a96", "#0e3d7e"]


def _ordinal(n):
    """n colores ordenados (claro -> oscuro) de la rampa azul, desde el paso 250."""
    tramo = RAMPA_AZUL[3:]
    if n == 1:
        return [tramo[-1]]
    return [tramo[round(k * (len(tramo) - 1) / (n - 1))] for k in range(n)]


def _estilo(ax):
    ax.spines[["top", "right"]].set_visible(False)
    ax.spines[["left", "bottom"]].set_color("#c2c2c2")
    ax.tick_params(colors=TEXTO_2)
    ax.grid(axis="y", color="#e7e7e7")
    ax.set_axisbelow(True)


def dibujar_valor_presupuestos(BPs, BIs, valor, ruta):
    """Como la Figura 5: valor óptimo de (2) frente a B_P, una línea por B_I."""
    fig, ax = plt.subplots(figsize=(7.2, 4.6))
    for bi, color in zip(BIs, _ordinal(len(BIs))):
        ys = [valor[bp, bi] for bp in BPs]
        ax.plot(BPs, ys, color=color, lw=2, marker="o", ms=7, label=f"B_I = {bi}")
    ax.set_xticks(BPs)
    ax.set_xlim(BPs[0] - 6, BPs[-1] + 6)
    ax.set_xlabel("Presupuesto de protección B_P")
    ax.set_ylabel("Valor óptimo Σ ζ(t)")
    ax.set_title("Valor óptimo del modelo trinivel según los presupuestos", fontsize=11)
    ax.legend(frameon=False, fontsize=8.5, title="Presupuesto de ataque", title_fontsize=8.5)
    _estilo(ax)
    fig.tight_layout()
    fig.savefig(ruta, dpi=160)
    plt.close(fig)


def dibujar_mapa_calor(BPs, BIs, tabla, titulo, etiqueta, ruta, fmt="{:.2f}", invertir=False):
    """Mapa de calor de una tabla B_P x B_I (rampa secuencial de un solo tono)."""
    import numpy as np
    from matplotlib.colors import LinearSegmentedColormap

    cmap = LinearSegmentedColormap.from_list("azul", RAMPA_AZUL[::-1] if invertir else RAMPA_AZUL)
    M = np.array([[tabla[bp, bi] for bi in BIs] for bp in BPs])
    fig, ax = plt.subplots(figsize=(6.2, 4.4))
    im = ax.imshow(M, cmap=cmap, aspect="auto")
    vmin, vmax = M.min(), M.max()
    for a in range(len(BPs)):
        for b in range(len(BIs)):
            frac = 0 if vmax == vmin else (M[a, b] - vmin) / (vmax - vmin)
            oscuro = frac > 0.55 if not invertir else frac < 0.45
            ax.text(b, a, fmt.format(M[a, b]), ha="center", va="center", fontsize=9.5,
                    color="white" if oscuro else TEXTO)
    ax.set_xticks(range(len(BIs)), [str(b) for b in BIs])
    ax.set_yticks(range(len(BPs)), [str(b) for b in BPs])
    ax.set_xlabel("Presupuesto de ataque B_I")
    ax.set_ylabel("Presupuesto de protección B_P")
    ax.set_title(titulo, fontsize=11)
    cb = fig.colorbar(im, ax=ax, shrink=0.85)
    cb.set_label(etiqueta)
    cb.outline.set_visible(False)
    for s in ax.spines.values():
        s.set_visible(False)
    fig.tight_layout()
    fig.savefig(ruta, dpi=160)
    plt.close(fig)


def dibujar_trayectorias_presupuestos(BPs, BIs, phi, T, ruta):
    """Como la Figura 6: phi(t) total para cada B_I, un panel por B_P."""
    n = len(BPs)
    cols = 3
    filas = (n + cols - 1) // cols
    fig, axs = plt.subplots(filas, cols, figsize=(12, 3.3 * filas), sharey=True)
    axs = axs.ravel()
    colores = _ordinal(len(BIs))
    ts = list(range(0, T + 1))
    for k, bp in enumerate(BPs):
        ax = axs[k]
        for bi, color in zip(BIs, colores):
            ax.plot(ts, [1.0] + phi[bp, bi], color=color, lw=2, marker="o", ms=3.5,
                    label=f"B_I = {bi}")
        ax.set_title(f"B_P = {bp}", fontsize=10)
        ax.set_xticks(ts[::2])
        ax.set_xlabel("Periodo t", fontsize=8.5)
        _estilo(ax)
        if k % cols == 0:
            ax.set_ylabel("φ(t) total")
    for ax in axs[n:]:
        ax.axis("off")
    axs[n - 1].legend(frameon=False, fontsize=8.5, loc="lower right")
    fig.suptitle("Trayectorias de rendimiento del sistema según los presupuestos", fontsize=11.5)
    fig.tight_layout()
    fig.savefig(ruta, dpi=160)
    plt.close(fig)


def dibujar_binivel_trinivel(filas, ruta):
    """Como la Tabla 10: valor del peor ataque sin protección, con la protección del modelo
    binivel y con la protección óptima trinivel, para cada B_I."""
    import numpy as np

    etiquetas = ["(a) Sin protección", "(b) Protección binivel", "(c) Protección trinivel"]
    claves = ["valor_sin_proteccion", "valor_binivel", "valor_trinivel"]
    colores = _ordinal(3)
    BIs = [f["B_I"] for f in filas]
    x = np.arange(len(BIs))
    ancho = 0.26
    fig, ax = plt.subplots(figsize=(8, 4.6))
    for k, (et, cl, co) in enumerate(zip(etiquetas, claves, colores)):
        vals = [f[cl] for f in filas]
        barras = ax.bar(x + (k - 1) * ancho, vals, width=ancho - 0.02, color=co, label=et,
                        edgecolor="white", linewidth=1)
        for b, v in zip(barras, vals):
            ax.text(b.get_x() + b.get_width() / 2, v + 0.03, f"{v:.2f}", ha="center",
                    fontsize=7.5, color=TEXTO)
    ax.set_xticks(x, [f"B_I = {b}\n(B_P = {f['B_P']})" for b, f in zip(BIs, filas)], fontsize=8.5)
    ax.set_ylabel("Valor del peor caso Σ ζ(t)")
    ax.set_title("Binivel frente a trinivel (B_P = coste de proteger el ataque binivel)",
                 fontsize=11)
    ax.legend(frameon=False, fontsize=8.5)
    _estilo(ax)
    fig.tight_layout()
    fig.savefig(ruta, dpi=160)
    plt.close(fig)
