# Protección–interdicción–restauración en redes interdependientes

Ilustración, con una instancia pequeña, del modelo trinivel defensor–atacante–defensor de

> Ghorbani-Renani, N., González, A. D., Barker, K., & Morshedlou, N. (2020).
> *Protection-interdiction-restoration: Tri-level optimization for enhancing interdependent
> network resilience.* Reliability Engineering & System Safety, 199, 106907.

Trabajo de la asignatura **Optimización en Redes** (Ingeniería Matemática).

El proyecto resuelve de forma exacta una instancia de dos redes interdependientes (agua y
electricidad), reproduce a pequeña escala los análisis de la sección 5.3 del artículo y
genera los datos de una página web interactiva (carpeta `docs/`).

$$
\min_{y}\;\max_{z}\;\min_{\text{RRP}}\;\sum_{t\in T}\zeta(t),
\qquad
\zeta(t)=1-\frac{\sum_{k}\sum_{i} w_{it}\,\eta_{it}}{\sum_{k}\sum_{i} w_{it}\,\eta_{ite}}
\qquad (1),(2)
$$

1. **Defensor**: decide qué nodos proteger ($y_i=1$), con presupuesto $B_P$ (3). Un nodo protegido es invulnerable.
2. **Atacante**: decide qué nodos atacar ($z_i=1$), con presupuesto $B_I$ (4).
3. **Defensor**: resuelve el problema de restauración (RRP). Asigna y programa los equipos de reparación y enruta el flujo periodo a periodo para minimizar la demanda no atendida acumulada (restricciones (9)–(58)).

---

## Estructura del repositorio

```
src/
  instance.py      Instancia: topología, candidatos N', dependencias Ψ, parámetros aleatorios
  rrp.py           Tercer nivel: RRP como MILP (PuLP), η_ite y configuración del solver
  trilevel.py      Enumeración exacta y descomposición por recubrimiento (Algoritmos 1 y 2)
  experiments.py   Experimentos, tablas CSV, figuras y docs/data/results.json
  figuras.py       Figuras con matplotlib (textos en español)
tests/             Tests con pytest (RRP, trinivel, verificación cruzada de solvers)
notebooks/         escenario_base.ipynb: ejecución comentada del escenario base
figures/           Figuras PNG para el informe
tablas/            Tablas CSV (separador ';', abren directamente en Excel)
docs/              Página web estática (GitHub Pages) y docs/data/results.json
```

## Instalación

Se necesita Python 3.10 o superior. Se recomienda un entorno virtual:

```bash
python -m venv .venv
# Windows (Git Bash):  source .venv/Scripts/activate
# Linux / macOS:       source .venv/bin/activate
pip install -r requirements.txt
```

**Importante: hay que usar PuLP 2.x.** `requirements.txt` fija `pulp>=2.8,<3`. PuLP 4 cambió la API y ya no incluye
el solver CBC, mientras que PuLP 2.x lo trae integrado y no hace falta instalar nada más. `highspy`
proporciona el solver HiGHS, que se usa como alternativa y para la verificación cruzada.

## Cómo ejecutar

| Qué | Comando | Tiempo aprox. |
|---|---|---|
| Tests rápidos | `pytest -m "not lento"` | 1,5 min |
| Todos los tests | `pytest` | 8 min |
| Todos los experimentos (figuras, CSV, JSON) | `python src/experiments.py` | 21 min (CBC) |
| Lo mismo con HiGHS (más rápido) | `python src/experiments.py --solver highs` | — |
| Notebook del escenario base | abrir `notebooks/escenario_base.ipynb` | 1 min |
| Una restauración concreta | ver el ejemplo de abajo | < 1 s |

```python
import sys; sys.path.insert(0, "src")
from instance import crear_instancia
from rrp import resolver_rrp, describir
from trilevel import resolver_enumeracion, resolver_descomposicion

inst = crear_instancia()                                  # semilla 2020, T = 11
print(describir(inst, resolver_rrp(inst, protegidos=(), atacados=("A2", "A3"))))
sol = resolver_descomposicion(inst, B_P=80, B_I=140)      # algoritmo del artículo
print(sorted(sol.protegidos), sorted(sol.atacados), sol.valor)
```

**Solver.** Por defecto se usa CBC sin preprocesado (`preprocess off`); el motivo se explica en
[Decisiones de implementación](#decisiones-de-implementación). Para usar HiGHS hay dos opciones:
`configurar_solver("highs")` en Python, o la variable de entorno `TRINIVEL_SOLVER=highs`.

---

## La instancia

![Instancia](figures/instancia.png)

Hay dos redes de 8 nodos. Los arcos son no dirigidos y cada red transporta su propio producto.

| Red | Oferta (S) | Tránsito | Demanda (d) |
|---|---|---|---|
| Agua | A1 (60), A2 (45) | A3, A4 | A5 (20), A6 (15), A7 (20), A8 (25) |
| Electricidad | E1 (70), E2 (50) | E3, E4 | E5 (25), E6 (20), E7 (20), E8 (25) |

- **Candidatos $N'$.** Son los 4 nodos de mayor grado de cada red; los empates se deshacen por la capacidad incidente (sección 5.1 del artículo). Resultan A1–A4 y E1–E4.
- **Interdependencia Ψ.** La electricidad depende del agua, que refrigera las centrales: E1 ← A3 y E2 ← A2. Como opción hay además una dependencia en sentido contrario, A4 ← E4 (la bomba central depende de la subestación sur, como en el apagón ibérico de 2025): se activa con `crear_instancia(dependencia_agua_de_electricidad=True)`. La restricción (40) exige que el padre sea un nodo candidato.
- **Parámetros (semilla 2020, sección 5.2).**
  - Costes y tasas: $CP\sim U(20,40)$, $CI\sim U(50,70)$ (redondeados a enteros) y $\lambda\sim U(0{,}1;\,1)$. La duración de una reparación es $\lceil 1/\lambda_i\rceil$ periodos: 2 para la mayoría de nodos, 3 para E2 y 4 para A3.
  - Pesos: $w=2$ en los nodos de demanda de agua y $w=1$ en los de electricidad, iguales dentro de cada red.
  - Equipos: un equipo de reparación por red.
  - Horizonte: $T=11$. Es la suma de las duraciones de los candidatos de la red más exigente (10 periodos) más un periodo para ver funcionar el último nodo reparado. Así siempre se puede reparar todo, como exige (31).
- **Demanda sin disrupción.** Con todo operativo se atiende toda la demanda, de modo que $\eta_{ite}=d_i$. Lo calcula `demanda_sin_disrupcion`.

---

## Correspondencia código ↔ ecuaciones del artículo

En el caso de estudio sólo se protegen y atacan **nodos** ($A'=\varnothing$), así que se usan las
restricciones de nodos. Las de arcos —(9), (11), (12), (15), (17), (24), (27)–(29), (33),
(35), (37), (51)–(53) y (57)— no aparecen.

Cada restricción del modelo PuLP lleva **el número de su ecuación en el nombre** (`c25_A2_A4_3`,
`c58_A3_5`...), de modo que se puede inspeccionar con `prob.constraints`.

### Tercer nivel: RRP (`src/rrp.py`, función `resolver_rrp`)

| Ecuación | Significado | En el código |
|---|---|---|
| (1), (2) | $\zeta(t)$ y objetivo $\min\sum_t\zeta(t)$ | `zeta_expr`, `objetivo` |
| $\eta_{ite}$ | Demanda atendida sin disrupción | `demanda_sin_disrupcion()` |
| (10) → (54)–(56) | $F_i = z_i(1-y_i)$, linealizada | `c54_*`, `c55_*`, `c56_*` |
| (13), (14) | $\alpha_i = 1-F_i$ (operativo tras el ataque), con $\varepsilon=10^{-3}$ | `c13_*`, `c14_*` |
| (16) | Un nodo operativo no se reactiva | `c16_*` |
| (18) | Nada dañado funciona en $t=1$ | `c18_*` |
| (19), (20), (21) | Conservación de flujo: oferta, tránsito y demanda | `c19_*`, `c20_*`, `c21_*` |
| (22), (23) | $\eta\le d$ y $x\le u$ | cotas `upBound` de las variables |
| (25), (26) | Flujo sólo si los extremos candidatos están operativos o reparados | `c25_*`, `c26_*` |
| (30) | Reparación sin interrupciones | `c30_*` |
| (31) | Trabajo $\ge F_i/\lambda_i$: todo se repara dentro de $T$ | `c31_*` |
| (32) | Trabajo $< F_i/\lambda_i+1$, en forma entera: $\le\lceil 1/\lambda_i\rceil F_i$ | `c32_*` |
| (34) → (58) | Reactivado en $t$ sólo si la reparación terminó en $t-1$ o antes | `c58_*` |
| (36) | Un nodo lo repara un único equipo (sólo si $R^k>1$) | `c36_*` |
| (38) | Como mucho un equipo por nodo y periodo | `c38_*` |
| (39) | Cada equipo trabaja en un nodo por periodo | `c39_*` |
| (40) | Interdependencia: los padres de los extremos deben estar operativos | `c40_*` |
| (41)–(50) | Naturaleza de las variables | definición de `eta`, `x`, `F`, `alpha`, `ap`, `beta` |

Variables (Tabla 2 del artículo):

| Artículo | Código |
|---|---|
| $\eta_{it}$ | `eta[i, t]` |
| $x_{ijt}$ | `x[i, j, t]` (un arco no dirigido da dos variables, una por sentido) |
| $F_i$ | `F[i]` |
| $\alpha_i$ | `alpha[i]` |
| $\alpha'^{kr}_{it}$ | `ap[i, r, t]` |
| $\beta_{it}$ | `beta[i, t]` |

### Primer y segundo nivel (`src/trilevel.py`)

| Elemento | En el código |
|---|---|
| (3) presupuesto de protección | `planes_maximales(..., inst.CP, B_P)` y restricción del RPP |
| (4) presupuesto de ataque | `planes_maximales(..., inst.CI, B_I)` y restricción del RIP |
| RPP: $\max\ W\cdot(\text{protegidos atacados})+(\text{otros protegidos})$, con $W=\lvert N'\rvert+1$ | `resolver_descomposicion` |
| RIP: $\max\ W\cdot(\text{atacados no protegidos})+(\text{otros atacados})$ | `algoritmo_interdiccion` |
| Corte del RPP: $\sum_{i\in Z^*} y_i\ge 1$ | `corte_k` en `resolver_descomposicion` |
| Corte del RIP: $\sum_{i\notin Z^s} z_i\ge 1$ | `corte_k` en `algoritmo_interdiccion` |
| Algoritmo 1 (cota superior $\bar P$) y Algoritmo 2 (cota inferior $\underline P$) | comentados paso a paso con la numeración del artículo |

---

## Métodos de resolución

1. **Enumeración exacta** (`resolver_enumeracion`).
   - Para cada plan de protección *maximal* (no cabe ningún nodo más en $B_P$) se busca el peor ataque maximal sobre los nodos no protegidos, evaluando cada ataque con el RRP. Se elige la protección con menor peor caso.
   - Basta con planes maximales por la monotonía del modelo (sección 4 del artículo): proteger más nunca empeora y atacar más nunca mejora.
   - Como el RRP sólo depende del conjunto de nodos dañados $D=Z\setminus Y$, la caché (`EvaluadorRRP`) se indexa por $D$. Hay como mucho $2^8=256$ conjuntos distintos; en toda la rejilla se resuelven 163.
2. **Descomposición por recubrimiento modificada** (`resolver_descomposicion`, sección 4.1 del artículo).
   - El Algoritmo 1 propone protecciones con el RPP.
   - El Algoritmo 2 devuelve el peor ataque con el RIP.
   - Los cortes supervalidos van eliminando soluciones hasta que el RPP se vuelve infactible.
   - Cada iteración se registra (protección, ataque, valor y cota superior), como en la Tabla 6.

Los dos métodos dan el mismo valor óptimo en los 40 escenarios calculados. Lo comprueban
`experiments.py` y `tests/test_trilevel.py`.

## Decisiones de implementación

Son aclaraciones o pequeñas adaptaciones respecto al artículo. Ninguna cambia el valor óptimo.

1. **Forma entera de (32).** Como el trabajo total es entero, $\sum\alpha' < F_i/\lambda_i+1$ equivale a $\sum\alpha'\le\lceil F_i/\lambda_i\rceil$.
2. **Los equipos sólo trabajan en nodos dañados** ($\alpha'_{irt}\le F_i$, restricción `cF_*`). En el artículo nada impide asignar un equipo a un nodo sano, ya que (31)–(32) se relajan con $\alpha_i=1$. Esta restricción no altera el óptimo y deja limpio el calendario.
3. **Big-M.** $M=T+1$. Supera el tiempo máximo de reparación (texto tras (58)) y cualquier suma de $\alpha'$.
4. **Desempate lexicográfico.** Al obtener el detalle de una solución, una segunda resolución fija la demanda atendida $\eta$ óptima y, entre las soluciones con ese valor, elige la que repara antes y mueve menos flujo. El objetivo (2) no penaliza reparar tarde un nodo cuya reparación no mejora el servicio, ni los flujos circulares.
5. **Corte del RPP sobre el ataque efectivo** $Z^*\setminus Y$. Si el RIP incluye algún nodo ya protegido (porque sobra presupuesto), un corte literal $\sum_{i\in Z^*}y_i\ge1$ podría no excluir la protección actual, y el algoritmo podría repetirla indefinidamente. Con el ataque efectivo, cada corte excluye la protección vigente y el algoritmo termina. El corte sigue siendo válido: cualquier protección que no cubra $Z^*\setminus Y$ tiene un peor caso $\ge \underline P \ge \bar P$.
6. **Cascada de un nivel.** (40) mira el estado de daño o reparación del padre ($\alpha+\beta$), no su flujo, igual que en el artículo. En esta instancia no hay cadenas de dependencias.
7. **CBC sin preprocesado.** Con sus opciones por defecto, CBC devolvía *"Optimal"* con un valor peor que el óptimo en 3 de los 256 conjuntos dañados posibles; por ejemplo, 5,72 en lugar de 5,48 para $D=\{A1,A2,A3,A4,E2\}$. Lo detectó la comprobación de monotonía. Con `preprocess off`, CBC coincide con HiGHS en los 256 casos. `tests/test_solver.py` mantiene esta verificación cruzada.

---

## Resultados

La rejilla de presupuestos es la del artículo: $B_P\in\{0,40,80,120,160\}$ y $B_I\in\{70,140,210,280\}$.
Como $CP\le 40$ y $CI\le 70$, cada escalón garantiza poder proteger o atacar un nodo más.

### Escenario base ($B_P=80$, $B_I=140$)

![Solución base](figures/fig_solucion_base.png)

- **Solución.** Se protegen **A1 y A3**, el atacante ataca **A2 y A4**, y $\sum\zeta(t)=1{,}12$. E2 cae por cascada porque su padre, A2, está atacado.
- **Restauración.** El equipo de agua repara A2 en $t=1$–$2$ y A4 en $t=3$–$4$. El sistema se recupera por completo en $t=5$.
- **Algoritmo.** Termina en 7 pasos (`tablas/tabla6_iteraciones_base.csv`).
- **Interpretación.** Proteger el nodo de mayor grado, A4, *no* es óptimo: con A3 + A4 el peor caso es 1,92. A3 es la pieza clave porque tiene la reparación más larga (4 periodos) y es el padre de E1.

![Trayectorias](figures/fig4_trayectorias_base.png)

### Valor óptimo por escenario (Tabla 8)

| $B_P$ \ $B_I$ | 70 | 140 | 210 | 280 |
|---|---|---|---|---|
| 0 | 1,12 | 2,48 | 4,40 | 5,28 |
| 40 | 0,56 | 1,92 | 2,56 | 3,12 |
| 80 | 0,48 | 1,12 | 1,60 | 2,00 |
| 120 | 0,32 | 0,96 | 1,44 | 1,84 |
| 160 | 0,32 | 0,56 | 0,88 | 0,88 |

- **Tendencia (figura 5).** El valor mejora al aumentar $B_P$ y empeora al aumentar $B_I$. Con $B_P=160$, la protección hace que el atacante no gane nada pasando de 210 a 280.
- **Rendimiento inmediato (Tabla 9).** Igual que en el artículo, más protección no implica mejor rendimiento justo después del ataque. Con $B_I=140$:
  - con $B_P=0$: $\varphi(1)=0{,}32$ y $\sum\zeta=2{,}48$;
  - con $B_P=40$: $\varphi(1)=0{,}28$ y $\sum\zeta=1{,}92$.

  Ambos jugadores optimizan la pérdida acumulada, no la del instante del ataque.
- **Binivel frente a trinivel (Tabla 10).**
  - Proteger los nodos que atacaría el modelo binivel ya reduce mucho la pérdida.
  - La protección trinivel es mejor en cuanto $B_I\ge140$; con $B_I=280$ consigue 1,52 frente a 2,00 (−24 %).
  - En ese caso el modelo trinivel protege dos nodos eléctricos (E1, E3) en lugar de limitarse a lo que atacaría el binivel.
- **Monotonía.** Se comprueba para *todos* los subconjuntos de $N'$:
  - para el RRP en el conjunto dañado;
  - para el peor caso en la protección, con los cuatro valores de $B_I$.

  Hay 0 violaciones en 5 × 1.024 pares (`tablas/monotonia.csv`).
- **Dependencia opcional A4 ← E4.** Cambia las decisiones a partir de $B_P=80$. Por ejemplo, con $(80,140)$ el valor pasa de 1,12 a 1,20 y el atacante pasa a atacar E3 y E4, porque tirar E4 deja además sin servicio la bomba A4 (`tablas/dependencia_opcional.csv`).

| Figura / tabla del artículo | Archivo |
|---|---|
| Tabla 6 (iteraciones) | `tablas/tabla6_iteraciones_base.csv` |
| Figura 4 (trayectorias) | `figures/fig4_trayectorias_base.png` |
| Tabla 7 (decisiones) | `tablas/tabla7_decisiones.csv` |
| Tabla 8 y Figura 5 | `tablas/tabla8_valor_objetivo.csv`, `figures/fig5_valor_presupuestos.png`, `figures/tabla8_mapa_calor.png` |
| Tabla 9 | `tablas/tabla9_rendimiento_t1.csv`, `figures/tabla9_mapa_calor.png` |
| Figura 6 | `figures/fig6_trayectorias_presupuestos.png` |
| Tabla 10 | `tablas/tabla10_binivel_trinivel.csv`, `figures/tabla10_binivel_trinivel.png` |

## Tests

| Archivo | Qué comprueba |
|---|---|
| `tests/test_rrp.py` | $F=z(1-y)$ en los cuatro casos; duración $\lceil1/\lambda\rceil$ y vuelta a funcionar en fin + 1; un equipo repara un nodo a la vez y todo dentro de $T$; un hijo no tiene servicio si su padre está caído; dependencia opcional; el desempate no cambia el valor |
| `tests/test_trilevel.py` | planes maximales; enumeración = descomposición y la cota superior no crece; monotonía en protección y en ataque (lentos) |
| `tests/test_solver.py` | CBC (configuración del proyecto) coincide con HiGHS, incluidos los casos en que CBC por defecto fallaba |

---

## Página web (GitHub Pages)

La carpeta `docs/` contiene una página estática (HTML + CSS + JavaScript, sin servidor). Lee
`docs/data/results.json` y permite reproducir paso a paso la protección, el ataque, la cascada
y la restauración de cada escenario de presupuestos.

Contenido de la página:

| Pestaña | Qué muestra |
|---|---|
| Simulación paso a paso | Las dos redes con sus dependencias; pasos 1 Protección, 2 Ataque, 3 Cascada y 4 Restauración (deslizador t = 1..T, equipo trabajando, flujo con grosor proporcional a la cantidad); curva φ(t) con el área de pérdida y Σζ(t); calendario de los equipos. Cada paso explica las ecuaciones que intervienen |
| Rejilla de presupuestos | Mapa de calor B_P × B_I (Tabla 8 / Fig. 5) del valor óptimo o de φ(1) (Tabla 9); al pulsar una celda se simula ese escenario |
| Binivel frente a trinivel | Comparación (a) sin protección, (b) protección del binivel y (c) óptimo trinivel (Tabla 10) |
| Iteraciones del algoritmo | Registro de la descomposición (Algoritmos 1 y 2, como la Tabla 6) y evolución de la cota superior |
| Instancia y modelo | Parámetros de los candidatos y resumen del modelo |

Los selectores de B_P, B_I y la casilla de la dependencia opcional cambian el escenario. El
estado queda en la dirección, así que se puede enlazar una vista concreta, por ejemplo
`index.html#bp=80&bi=140&dep=0&paso=4&t=3&vista=sim` (`vista` puede ser `sim`, `rejilla`,
`binivel`, `iter` o `modelo`).

**Para verla en local**, sirve la carpeta con un servidor estático. Abrir el archivo con doble
clic no funciona, porque el navegador bloquea la lectura del JSON:

```bash
python -m http.server 8000 --directory docs
# y abrir http://localhost:8000
```

**Para publicarla en GitHub Pages:**

1. Sube el repositorio a GitHub con la carpeta `docs/` en la rama `main`.
2. En GitHub, entra en **Settings → Pages**.
3. En *Build and deployment*, elige *Source*: **Deploy from a branch**; *Branch*: **main**; carpeta: **/docs**. Pulsa **Save**.
4. En uno o dos minutos la página estará en `https://<usuario>.github.io/<repositorio>/`.

Si se cambian los experimentos, hay que volver a ejecutar `python src/experiments.py` para
regenerar `docs/data/results.json` y subir el cambio.
