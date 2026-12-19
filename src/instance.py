"""
Instancia pequeña de dos redes interdependientes (agua y electricidad) para ilustrar
el modelo trinivel protección–interdicción–restauración de

    Ghorbani-Renani, González, Barker & Morshedlou (2020),
    Reliability Engineering & System Safety 199, 106907.

Notación (Tabla 1 del artículo):
    K           conjunto de redes                      -> REDES
    N^k         nodos de la red k                      -> Instancia.nodos (campo 'red')
    N_s^k, N_d^k nodos de oferta / demanda              -> campo 'tipo'
    A^k         arcos (no dirigidos) de la red k        -> Instancia.arcos
    N'^k        nodos candidatos (proteger/atacar)      -> Instancia.candidatos
    Psi         interdependencias (hijo, padre)         -> Instancia.dependencias
    S_i, d_i    oferta máxima / demanda                 -> campos 'S' y 'd'
    u_ij        capacidad del arco                      -> tercer elemento de cada arco
    CP_i, CI_i  coste de proteger / atacar el nodo i    -> Instancia.CP, Instancia.CI
    lambda_i    tasa de restauración del nodo i         -> Instancia.lam
    w_it        peso de importancia del nodo de demanda -> Instancia.w
    R^k         equipos de reparación de la red k       -> Instancia.equipos
    T           horizonte de planificación              -> Instancia.T

Como en el caso de estudio del artículo (sección 5.1), sólo los NODOS pueden protegerse o
atacarse, y los candidatos N' se eligen por grado.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

REDES = ("agua", "electricidad")

# ---------------------------------------------------------------------------
# Topología fija (los parámetros aleatorios se generan después con semilla)
# ---------------------------------------------------------------------------
# id: (red, tipo, nombre descriptivo, S oferta, d demanda, posición (x, y) para dibujar)
_NODOS = {
    # --- Red de agua ---------------------------------------------------------
    "A1": ("agua", "oferta",   "Potabilizadora norte", 60, 0, (0.0, 3.0)),
    "A2": ("agua", "oferta",   "Pozos sur",            45, 0, (0.0, 0.0)),
    "A3": ("agua", "transito", "Bombeo norte",          0, 0, (1.5, 3.0)),
    "A4": ("agua", "transito", "Bombeo central",        0, 0, (1.5, 1.2)),
    "A5": ("agua", "demanda",  "Barrio norte",          0, 20, (3.0, 3.6)),
    "A6": ("agua", "demanda",  "Hospital",              0, 15, (3.8, 2.4)),
    "A7": ("agua", "demanda",  "Barrio este",           0, 20, (3.0, 1.2)),
    "A8": ("agua", "demanda",  "Polígono industrial",   0, 25, (3.0, 0.0)),
    # --- Red eléctrica ---------------------------------------------------------
    "E1": ("electricidad", "oferta",   "Central térmica",     70, 0, (7.5, 3.0)),
    "E2": ("electricidad", "oferta",   "Central ciclo comb.", 50, 0, (7.5, 0.0)),
    "E3": ("electricidad", "transito", "Subestación norte",    0, 0, (9.0, 3.0)),
    "E4": ("electricidad", "transito", "Subestación sur",      0, 0, (9.0, 1.2)),
    "E5": ("electricidad", "demanda",  "Barrio norte",         0, 25, (10.5, 3.6)),
    "E6": ("electricidad", "demanda",  "Hospital",             0, 20, (11.3, 2.4)),
    "E7": ("electricidad", "demanda",  "Barrio este",          0, 20, (10.5, 1.2)),
    "E8": ("electricidad", "demanda",  "Polígono industrial",  0, 25, (10.5, 0.0)),
}

# Arcos no dirigidos (i, j, capacidad u_ij). Cada red transporta su propio producto.
_ARCOS = [
    # Agua
    ("A1", "A3", 40), ("A1", "A4", 40), ("A2", "A4", 35), ("A2", "A8", 20),
    ("A3", "A4", 25), ("A3", "A5", 25), ("A3", "A6", 20), ("A4", "A6", 15),
    ("A4", "A7", 25), ("A4", "A8", 25), ("A5", "A7", 15),
    # Electricidad
    ("E1", "E3", 50), ("E1", "E4", 30), ("E2", "E3", 20), ("E2", "E4", 40),
    ("E2", "E8", 20), ("E3", "E4", 30), ("E3", "E5", 30), ("E3", "E6", 25),
    ("E4", "E7", 25), ("E4", "E8", 30), ("E6", "E7", 15),
]

# Interdependencia física Psi: (hijo, padre). El hijo sólo funciona si el padre está operativo.
# Como en el artículo, la electricidad depende del agua (refrigeración de las centrales).
# Nota: la restricción (40) exige que el padre sea un nodo CANDIDATO (ī ∈ N'^k̄).
_DEP_ELEC_DEPENDE_AGUA = [
    ("E1", "A3"),  # la central térmica se refrigera con agua del bombeo norte
    ("E2", "A2"),  # el ciclo combinado toma agua de los pozos sur
]
# Dependencia opcional en sentido contrario (apagón ibérico de 2025):
_DEP_AGUA_DEPENDE_ELEC = [
    ("A4", "E4"),  # el bombeo central necesita la subestación sur
]


@dataclass
class Instancia:
    nodos: dict                 # id -> dict(red, tipo, nombre, S, d, pos)
    arcos: list                 # lista de (i, j, u)
    candidatos: list            # N' (unión de N'^k)
    dependencias: list          # Psi: lista de (hijo, padre)
    CP: dict                    # coste de protección por candidato
    CI: dict                    # coste de interdicción por candidato
    lam: dict                   # tasa de restauración lambda_i por candidato
    w: dict                     # peso de importancia por nodo de demanda
    equipos: dict               # R^k: nº de equipos por red
    T: int                      # horizonte
    semilla: int = 0
    info: dict = field(default_factory=dict)

    # --- utilidades -----------------------------------------------------------
    def nodos_de(self, red, tipo=None):
        return [i for i, n in self.nodos.items()
                if n["red"] == red and (tipo is None or n["tipo"] == tipo)]

    def arcos_de(self, red):
        return [(i, j, u) for (i, j, u) in self.arcos if self.nodos[i]["red"] == red]

    def duracion(self, i):
        """Periodos de trabajo para reparar el nodo i: ceil(F_i / lambda_i), con F_i = 1.
        Es el único entero que satisface a la vez (31) y (32)."""
        return math.ceil(1.0 / self.lam[i] - 1e-9)

    def grado(self, i):
        return sum(1 for (a, b, _) in self.arcos if i in (a, b))


def crear_instancia(semilla: int = 2020,
                    n_candidatos_por_red: int = 4,
                    dependencia_agua_de_electricidad: bool = False,
                    equipos_por_red: int = 1,
                    peso_agua: float = 2.0,
                    peso_electricidad: float = 1.0,
                    T: int | None = None) -> Instancia:
    """Construye la instancia.

    - Candidatos N'^k: los `n_candidatos_por_red` nodos de mayor grado de cada red
      (desempate: mayor capacidad incidente), como en la sección 5.1 del artículo.
    - CP ~ U(20,40), CI ~ U(50,70), lambda ~ U(0.1,1) (sección 5.2), con semilla fija.
      Los costes se redondean a enteros para que las tablas sean legibles.
    - w: igual dentro de cada red, más peso al agua (sección 5.2).
    - T: si no se da, el mínimo que garantiza poder reparar TODO lo atacable de una red
      con un solo equipo (suma de duraciones de sus candidatos), para que (31) sea factible.
    """
    nodos = {i: dict(red=r, tipo=t, nombre=nom, S=S, d=d, pos=pos)
             for i, (r, t, nom, S, d, pos) in _NODOS.items()}
    arcos = list(_ARCOS)

    # Candidatos por grado (sin contar interdependencias, como en el artículo)
    def grado(i):
        return sum(1 for (a, b, _) in arcos if i in (a, b))

    def cap_incidente(i):
        return sum(u for (a, b, u) in arcos if i in (a, b))

    candidatos = []
    for red in REDES:
        ids = [i for i in nodos if nodos[i]["red"] == red]
        ids.sort(key=lambda i: (-grado(i), -cap_incidente(i), i))
        candidatos += sorted(ids[:n_candidatos_por_red])

    deps = list(_DEP_ELEC_DEPENDE_AGUA)
    if dependencia_agua_de_electricidad:
        deps += _DEP_AGUA_DEPENDE_ELEC
    for hijo, padre in deps:
        assert padre in candidatos, f"(40) exige que el padre {padre} sea candidato"

    # Parámetros aleatorios con semilla fija (orden de generación fijo)
    rng = np.random.default_rng(semilla)
    CP = {i: int(round(v)) for i, v in zip(candidatos, rng.uniform(20, 40, len(candidatos)))}
    CI = {i: int(round(v)) for i, v in zip(candidatos, rng.uniform(50, 70, len(candidatos)))}
    lam = {i: round(float(v), 3) for i, v in zip(candidatos, rng.uniform(0.1, 1.0, len(candidatos)))}

    w = {i: (peso_agua if n["red"] == "agua" else peso_electricidad)
         for i, n in nodos.items() if n["tipo"] == "demanda"}

    inst = Instancia(nodos=nodos, arcos=arcos, candidatos=candidatos, dependencias=deps,
                     CP=CP, CI=CI, lam=lam, w=w,
                     equipos={r: equipos_por_red for r in REDES}, T=0, semilla=semilla)
    if T is None:
        T = max(sum(inst.duracion(i) for i in candidatos if nodos[i]["red"] == red)
                for red in REDES) + 1
    inst.T = T
    return inst


if __name__ == "__main__":
    inst = crear_instancia()
    print("Candidatos:", inst.candidatos)
    for i in inst.candidatos:
        print(f"  {i:3s} grado={inst.grado(i)} CP={inst.CP[i]} CI={inst.CI[i]} "
              f"lambda={inst.lam[i]} duración={inst.duracion(i)}")
    print("T =", inst.T)
