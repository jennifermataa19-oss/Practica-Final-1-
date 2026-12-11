import math
import os
import re
import flet as ft

# El dibujo de los autómatas usa flet.canvas (incluido en Flet >= 0.7).
try:
    import flet.canvas as cv

    CANVAS_DISPONIBLE = True
except Exception:  # pragma: no cover - versiones muy antiguas de Flet
    cv = None
    CANVAS_DISPONIBLE = False

# --- Módulos de las prácticas 3 y 4 ------------------------------------------
from automata import Automata
from parser import AutomataParser
from exporter import AutomataExporter
from cerradura_lambda import CerraduraLambdaSimulador
from eliminacion_lambda import EliminadorLambda
from afn_a_afd import ConvertidorSubconjuntos
from minimizacion_afd import MinimizadorAFD
from validador_lote import ValidadorLote
from regex_parser import RegexParser, RegexSyntaxError
from thompson import ConstructorThompson
from eliminacion_estados import EliminadorEstados
from operaciones_avanzadas import OperacionesAvanzadas

# --- Módulo de Autómatas de Pila y Gramáticas (GIC) --------------------------
from automata_pila import AutomataPila, SimuladorPDA, EJEMPLOS_PDA
from gramatica_a_pda import (
    GramaticaIndependienteContexto,
    ConversorGICaPDA,
    EJEMPLOS_GIC,
)

# --- Módulo de Máquina de Turing (Práctica 8) --------------------------------
from maquina_turing import (
    MaquinaTuring,
    SimuladorMT,
    EJEMPLOS_MT,
)

# =============================================================================
# PALETA
# =============================================================================
FONDO = "#0e121a"
BARRA = "#121722"
TARJETA = "#171d2a"
TARJETA_2 = "#1d2535"
LIENZO = "#0f1520"
BORDE = "#283044"
TEXTO = "#e8ebf2"
TENUE = "#8a94aa"
ACENTO = "#6c8dff"
VERDE = "#3ddc97"
ROJO = "#ff6b6b"
AMBAR = "#ffb84d"
MORADO = "#b794f6"
CODIGO = "#0b0f17"

# Colores del diagrama
C_ARISTA = "#8191b8"
C_NODO = "#1b2438"
C_NODO_INICIAL = "#243463"
C_NODO_FINAL = "#14312d"
C_ETIQUETA = "#d3dbf2"


def mezclar(color, fondo, t):
    """Mezcla dos colores #rrggbb (t = peso de `color`). Sirve para fondos tenues."""

    def rgb(h):
        h = h.lstrip("#")
        return [int(h[i:i + 2], 16) for i in (0, 2, 4)]

    a, b = rgb(color), rgb(fondo)
    return "#" + "".join(f"{round(x * t + y * (1 - t)):02x}" for x, y in zip(a, b))


COLOR_TIPO = {
    "AFD": VERDE,
    "AFD (parcial)": ACENTO,
    "AFN": AMBAR,
    "AFN-λ": MORADO,
    "AP": MORADO,
}


# =============================================================================
# FUNCIONES AUXILIARES (no dependen de la interfaz)
# =============================================================================
SIMBOLOS_LAMBDA = {"λ", "ε", "Λ", "lambda", "Lambda", "", None}


def es_lambda(simbolo):
    return simbolo in SIMBOLOS_LAMBDA


def etiqueta_simbolo(simbolo):
    if isinstance(simbolo, tuple) and len(simbolo) == 3:
        ent, pop_s, push_s = simbolo
        e_txt = "λ" if es_lambda(ent) else str(ent)
        p_txt = "λ" if es_lambda(pop_s) else str(pop_s)
        a_txt = "λ" if es_lambda(push_s) else str(push_s)
        return f"{e_txt}, {p_txt} / {a_txt}"
    return "λ" if es_lambda(simbolo) else str(simbolo)


def _como_conjunto(destinos):
    if destinos is None:
        return set()
    if isinstance(destinos, (set, frozenset, list, tuple)):
        return set(destinos)
    return {destinos}


def formatear_conjunto(conjunto):
    """Devuelve un conjunto como texto ordenado: {q0, q1}."""
    return "{" + ", ".join(sorted(str(x) for x in conjunto)) + "}"


def clave_estado(nombre):
    """Orden natural: q2 antes que q10, y nombres raros al final sin romper el sort."""
    m = re.fullmatch(r"(\D*)(\d+)", str(nombre))
    if m:
        return (0, m.group(1), int(m.group(2)))
    return (1, str(nombre), 0)


def obtener_finales(automata):
    """Obtiene los estados de aceptación sin importar cómo se llame el atributo."""
    for attr in ("estados_aceptacion", "estados_finales", "finales"):
        if hasattr(automata, attr):
            return getattr(automata, attr)
    return set()


def clasificar_automata(auto):
    """Devuelve 'AP', 'AFD', 'AFD (parcial)', 'AFN' o 'AFN-λ' (solo para mostrar una etiqueta)."""
    if auto is None or not auto.estados:
        return None
    if getattr(auto, "es_pila", False):
        return "AP"
    tiene_lambda = False
    no_determinista = False
    for (_, simbolo), destinos in auto.transiciones.items():
        destinos = _como_conjunto(destinos)
        if not destinos:
            continue
        if es_lambda(simbolo):
            tiene_lambda = True
        elif len(destinos) > 1:
            no_determinista = True
    if tiene_lambda:
        return "AFN-λ"
    if no_determinista:
        return "AFN"
    simbolos = [s for s in auto.alfabeto if not es_lambda(s)]
    completo = all(
        _como_conjunto(auto.transiciones.get((e, s))) for e in auto.estados for s in simbolos
    )
    return "AFD" if completo else "AFD (parcial)"


def contar_transiciones(auto):
    return sum(len(_como_conjunto(d)) for d in auto.transiciones.values())


def con_scroll_horizontal(tabla):
    """Envuelve una tabla para que haga scroll horizontal sin romper el layout."""
    return ft.Row([tabla], scroll=ft.ScrollMode.AUTO)


def _destinos_de(auto, estado, simbolo):
    if simbolo == "λ":
        resultado = set()
        for k in SIMBOLOS_LAMBDA:
            resultado |= _como_conjunto(auto.transiciones.get((estado, k)))
        return resultado
    return _como_conjunto(auto.transiciones.get((estado, simbolo)))


def llenar_tabla_transiciones(
    tabla, auto, titulo_col="Estado", simbolos_extra=(), etiqueta_estado=None
):
    """
    Rellena un ft.DataTable con la tabla de transiciones de `auto`.
    - simbolos_extra: columnas adicionales (ej. 'λ' en Thompson).
    - etiqueta_estado: función opcional que devuelve texto extra para el estado.
    Si el autómata tiene transiciones λ se agrega la columna 'λ' automáticamente.
    """
    finales = obtener_finales(auto)
    simbolos = {etiqueta_simbolo(s) for s in set(auto.alfabeto) | set(simbolos_extra)}
    if any(
        es_lambda(s) and _como_conjunto(d) for (_, s), d in auto.transiciones.items()
    ):
        simbolos.add("λ")
    simbolos = sorted(simbolos, key=lambda x: (x == "λ", x))

    tabla.columns = [
        ft.DataColumn(ft.Text(titulo_col, weight=ft.FontWeight.BOLD, color=TEXTO))
    ] + [
        ft.DataColumn(ft.Text(s, weight=ft.FontWeight.BOLD, color=TEXTO)) for s in simbolos
    ]

    filas = []
    for est in sorted(auto.estados, key=clave_estado):
        prefijo = ""
        if est == auto.estado_inicial:
            prefijo += "→ "
        if est in finales:
            prefijo += "* "

        texto_estado = f"{prefijo}{est}"
        if etiqueta_estado:
            texto_estado += etiqueta_estado(est)

        color_estado = VERDE if est in finales else (ACENTO if est == auto.estado_inicial else TEXTO)
        celdas = [
            ft.DataCell(
                ft.Text(texto_estado, size=13, weight=ft.FontWeight.BOLD, color=color_estado)
            )
        ]
        for s in simbolos:
            destinos = _destinos_de(auto, est, s)
            if destinos:
                celdas.append(ft.DataCell(ft.Text(formatear_conjunto(destinos), size=13)))
            else:
                celdas.append(ft.DataCell(ft.Text("∅", size=13, color=TENUE)))
        filas.append(ft.DataRow(cells=celdas))

    tabla.rows = filas


# =============================================================================
# COMPONENTES VISUALES REUTILIZABLES
# =============================================================================
def tarjeta(contenido, titulo_txt=None, subtitulo=None, icono=None, col=None):
    """Caja con borde y esquinas redondeadas; es la unidad básica de la interfaz."""
    cuerpo = []
    if titulo_txt:
        textos = [ft.Text(titulo_txt, size=15, weight=ft.FontWeight.BOLD, color=TEXTO)]
        if subtitulo:
            textos.append(ft.Text(subtitulo, size=12, color=TENUE))
        cabecera = []
        if icono:
            cabecera.append(ft.Icon(icono, size=18, color=ACENTO))
        cabecera.append(ft.Column(textos, spacing=2))
        cuerpo.append(ft.Row(cabecera, spacing=10))
    cuerpo.extend(contenido if isinstance(contenido, (list, tuple)) else [contenido])
    return ft.Container(
        content=ft.Column(cuerpo, spacing=14),
        bgcolor=TARJETA,
        border=ft.border.all(1, BORDE),
        border_radius=14,
        padding=18,
        col=col,
    )


def encabezado_vista(texto, descripcion):
    return ft.Column(
        [
            ft.Text(texto, size=26, weight=ft.FontWeight.BOLD, color=TEXTO),
            ft.Text(descripcion, size=13, color=TENUE),
        ],
        spacing=4,
    )


def ficha(texto, color=ACENTO):
    """Etiqueta pequeña tipo 'chip' (prefijos, sufijos, símbolos...)."""
    return ft.Container(
        content=ft.Text(texto, size=13, color=color, font_family="Consolas"),
        padding=ft.padding.symmetric(horizontal=10, vertical=5),
        border_radius=8,
        bgcolor=mezclar(color, TARJETA, 0.14),
        border=ft.border.all(1, mezclar(color, TARJETA, 0.35)),
    )


def caja_codigo(control):
    """Fondo oscuro tipo terminal para textos de procedimiento."""
    return ft.Container(
        content=control,
        bgcolor=CODIGO,
        border=ft.border.all(1, BORDE),
        border_radius=10,
        padding=14,
    )


def nota(texto):
    return ft.Container(
        content=ft.Row(
            [
                ft.Icon(ft.icons.INFO_OUTLINE, size=16, color=ACENTO),
                ft.Text(texto, size=12, color=TENUE, expand=True),
            ],
            spacing=10,
            vertical_alignment=ft.CrossAxisAlignment.START,
        ),
        bgcolor=TARJETA_2,
        border_radius=10,
        padding=ft.padding.symmetric(horizontal=14, vertical=10),
    )


def campo(label, width=None, value=None, hint_text=None):
    return ft.TextField(
        label=label,
        width=width,
        value=value,
        hint_text=hint_text,
        text_size=14,
        filled=True,
        bgcolor=TARJETA_2,
        border_radius=10,
        border_color=BORDE,
        focused_border_color=ACENTO,
        label_style=ft.TextStyle(color=TENUE),
        content_padding=ft.padding.symmetric(horizontal=14, vertical=12),
    )


def boton_primario(texto, icono, on_click=None, disabled=False):
    return ft.ElevatedButton(
        text=texto,
        icon=icono,
        on_click=on_click,
        disabled=disabled,
        style=ft.ButtonStyle(
            bgcolor={
                "disabled": "#2a3245",
                "hovered": mezclar(ACENTO, "#ffffff", 0.85),
                "": ACENTO,
            },
            color={"disabled": "#6b7488", "": "#0b1020"},
            shape=ft.RoundedRectangleBorder(radius=10),
            padding=ft.padding.symmetric(horizontal=20, vertical=16),
            elevation=0,
        ),
    )


def boton_secundario(texto, icono, on_click=None, disabled=False):
    return ft.OutlinedButton(
        text=texto,
        icon=icono,
        on_click=on_click,
        disabled=disabled,
        style=ft.ButtonStyle(
            color={"disabled": "#5d667a", "": TEXTO},
            side=ft.BorderSide(1, BORDE),
            shape=ft.RoundedRectangleBorder(radius=10),
            padding=ft.padding.symmetric(horizontal=18, vertical=16),
        ),
    )


def estilo_tabla(tabla):
    tabla.border = ft.border.all(1, BORDE)
    tabla.border_radius = 10
    tabla.heading_row_color = TARJETA_2
    tabla.divider_thickness = 0.6
    tabla.column_spacing = 28
    return tabla


def bloque_fichas(titulo_txt, elementos, color, total=None, col=None):
    """Tarjeta con una lista de cadenas mostradas como fichas."""
    elementos = [str(x) if str(x) != "" else "λ" for x in elementos]
    if len(elementos) > 250:
        cuerpo = caja_codigo(
            ft.Text(", ".join(elementos), size=12, selectable=True, font_family="Consolas")
        )
    else:
        cuerpo = ft.Row(
            [ficha(x, color) for x in elementos], wrap=True, spacing=6, run_spacing=6
        )
    total = len(elementos) if total is None else total
    return tarjeta([cuerpo], f"{titulo_txt} ({total})", col=col)


# =============================================================================
# DIAGRAMA DE AUTÓMATAS (visualización interactiva + resaltado de simulación)
# =============================================================================
def _unitario(vx, vy):
    d = math.hypot(vx, vy) or 1.0
    return vx / d, vy / d


def _punto_en_borde(centro, hacia, radio):
    ux, uy = _unitario(hacia[0] - centro[0], hacia[1] - centro[1])
    return (centro[0] + ux * radio, centro[1] + uy * radio)


def _calcular_layout_inicial(estados, inicial, aristas, sep_x, sep_y):
    """Calcula las posiciones iniciales por capas (BFS desde el estado inicial)."""
    conjunto = set(estados)
    sucesores = {e: [] for e in estados}
    predecesores = {e: [] for e in estados}
    for (o, d) in aristas:
        if o != d:
            sucesores[o].append(d)
            predecesores[d].append(o)

    capa = {}
    if inicial in conjunto:
        capa[inicial] = 0
        cola = [inicial]
        while cola:
            u = cola.pop(0)
            for v in sorted(sucesores[u], key=clave_estado):
                if v not in capa:
                    capa[v] = capa[u] + 1
                    cola.append(v)

    capa_sueltos = (max(capa.values()) if capa else -1) + 1
    for e in estados:
        if e not in capa:
            capa[e] = capa_sueltos

    n_capas = max(capa.values()) + 1
    capas = [[] for _ in range(n_capas)]
    for e in estados:
        capas[capa[e]].append(e)

    ypos = {}

    def promedio_pred(e, k):
        ys = [ypos[p] for p in predecesores[e] if capa[p] == k - 1 and p in ypos]
        return (sum(ys) / len(ys) if ys else 1e9, clave_estado(e))

    for k, lista in enumerate(capas):
        if k > 0:
            lista.sort(key=lambda e, k=k: promedio_pred(e, k))
        for i, e in enumerate(lista):
            ypos[e] = (i - (len(lista) - 1) / 2) * sep_y

    return {e: (capa[e] * sep_x, ypos[e]) for e in estados}


def geometria_diagrama(auto, posiciones=None, estados_activos=None, aristas_activas=None):
    """
    Calcula la geometría del autómata usando exclusivamente flechas rectas.
    Permite resaltar un conjunto de `estados_activos` y `aristas_activas` (pares (origen, destino)).
    Devuelve (primitivas, etiquetas, ancho, alto, desplazamiento_x, desplazamiento_y).
    """
    estados = sorted(auto.estados, key=clave_estado)
    conjunto = set(estados)
    finales = set(obtener_finales(auto))
    inicial = auto.estado_inicial
    activos_set = set(estados_activos) if estados_activos else set()
    aristas_set = set(aristas_activas) if aristas_activas else set()

    # Aristas agrupadas: (origen, destino) -> símbolos
    aristas = {}
    for (origen, simbolo), destinos in auto.transiciones.items():
        for destino in _como_conjunto(destinos):
            if origen in conjunto and destino in conjunto:
                aristas.setdefault((origen, destino), set()).add(etiqueta_simbolo(simbolo))

    # Tamaños según la longitud de los nombres
    max_nombre = max((len(str(e)) for e in estados), default=1)
    radio = min(42.0, max(24.0, 4.6 * max_nombre + 8))
    fuente = 14 if max_nombre <= 3 else 12 if max_nombre <= 5 else 11 if max_nombre <= 7 else 10
    sep_x = 2 * radio + 180
    sep_y = 2 * radio + 120

    es_manual = posiciones is not None and all(e in posiciones for e in estados)
    if es_manual:
        pos = {e: tuple(posiciones[e]) for e in estados}
    else:
        pos = _calcular_layout_inicial(estados, inicial, aristas, sep_x, sep_y)

    def radio_ext(e):
        return radio + (5 if e in finales else 0)

    prims = []
    etiquetas = []
    lim = [math.inf, math.inf, -math.inf, -math.inf]  # minx, miny, maxx, maxy

    def abarcar(x, y, mx=0.0, my=None):
        my = mx if my is None else my
        lim[0] = min(lim[0], x - mx)
        lim[1] = min(lim[1], y - my)
        lim[2] = max(lim[2], x + mx)
        lim[3] = max(lim[3], y + my)

    def poner_etiqueta(x, y, texto, activa=False):
        etiquetas.append((x, y, texto, activa))
        abarcar(x, y, (len(texto) * 7.0 + 12) / 2, 9)

    # Estados
    for e in estados:
        x, y = pos[e]
        es_activo = e in activos_set
        prims.append(("estado", x, y, radio, e == inicial, e in finales, str(e), fuente, es_activo))
        abarcar(x, y, radio_ext(e) + (6 if es_activo else 2))
        if e == inicial:
            prims.append(("inicial", (x - radio_ext(e) - 1, y)))
            abarcar(x - radio_ext(e) - 42, y)

    # Transiciones (todas con segmentos rectos)
    orden = sorted(aristas.items(), key=lambda kv: (clave_estado(kv[0][0]), clave_estado(kv[0][1])))
    for (o, d), simbolos in orden:
        sep_etiq = " | " if any("," in s for s in simbolos) else ","
        texto = sep_etiq.join(sorted(simbolos, key=lambda s: (s == "λ", s)))
        ro, rd = radio_ext(o), radio_ext(d)
        es_activa = (o, d) in aristas_set

        if o == d:  # Bucle sobre el mismo estado como polilínea recta de 3 tramos
            x, y = pos[o]
            arriba = sum(
                1 for n in estados
                if n != o and abs(pos[n][0] - x) < ro * 2 and pos[n][1] < y
                and ((o, n) in aristas or (n, o) in aristas)
            )
            abajo = sum(
                1 for n in estados
                if n != o and abs(pos[n][0] - x) < ro * 2 and pos[n][1] > y
                and ((o, n) in aristas or (n, o) in aristas)
            )
            s = 1.0 if arriba > abajo else -1.0
            p0 = (x - 0.5 * ro, y + s * 0.866 * ro)
            p1 = (x - 22.0, y + s * (ro + 34.0))
            p2 = (x + 22.0, y + s * (ro + 34.0))
            tip = (x + 0.5 * ro, y + s * (0.866 * ro + 1.0))
            ux, uy = _unitario(tip[0] - p2[0], tip[1] - p2[1])
            fin = (tip[0] - ux * 6.0, tip[1] - uy * 6.0)

            prims.append(("polilinea", [p0, p1, p2, fin], es_activa))
            prims.append(("flecha", tip, (ux, uy), es_activa))
            abarcar(p1[0], p1[1], 4)
            abarcar(p2[0], p2[1], 4)
            poner_etiqueta(x, y + s * (ro + 46.0), texto, es_activa)
            continue

        (x0, y0), (x1, y1) = pos[o], pos[d]
        vx, vy = x1 - x0, y1 - y0
        dist = math.hypot(vx, vy) or 1.0
        ux, uy = vx / dist, vy / dist
        nx, ny = -uy, ux

        bidireccional = (d, o) in aristas
        desp = 11.0 if bidireccional else 0.0

        dx_o = math.sqrt(max(0.0, ro * ro - desp * desp))
        dx_d = math.sqrt(max(0.0, (rd + 1.0) ** 2 - desp * desp))

        ini = (x0 + nx * desp + ux * dx_o, y0 + ny * desp + uy * dx_o)
        tip = (x1 + nx * desp - ux * dx_d, y1 + ny * desp - uy * dx_d)
        fin = (tip[0] - ux * 6.0, tip[1] - uy * 6.0)

        prims.append(("linea", ini, fin, es_activa))
        prims.append(("flecha", tip, (ux, uy), es_activa))
        abarcar(ini[0], ini[1])
        abarcar(tip[0], tip[1])

        medio = ((ini[0] + tip[0]) / 2, (ini[1] + tip[1]) / 2)
        if bidireccional:
            signo = 1.0
        elif ny > 0.001:
            signo = -1.0
        elif ny < -0.001:
            signo = 1.0
        else:
            signo = 1.0 if nx < 0 else -1.0
        poner_etiqueta(medio[0] + nx * signo * 13.0, medio[1] + ny * signo * 13.0, texto, es_activa)

    margen = 36.0
    if es_manual:
        ancho = max(560.0, lim[2] + margen)
        alto = max(260.0, lim[3] + margen)
        ox, oy = 0.0, 0.0
    else:
        ancho_real = lim[2] - lim[0]
        alto_real = lim[3] - lim[1]
        ancho = max(560.0, ancho_real + 2 * margen)
        alto = max(260.0, alto_real + 2 * margen)
        ox = (ancho - ancho_real) / 2 - lim[0]
        oy = (alto - alto_real) / 2 - lim[1]
        if posiciones is not None:
            posiciones.clear()
            for e, (x, y) in pos.items():
                posiciones[e] = (x + ox, y + oy)

    return prims, etiquetas, ancho, alto, ox, oy


def _texto_canvas(x, y, valor, size, color, negrita=False):
    """Texto centrado en (x, y) dentro del canvas."""
    estilo = ft.TextStyle(
        size=size,
        color=color,
        weight=ft.FontWeight.BOLD if negrita else ft.FontWeight.W_500,
    )
    try:
        return cv.Text(x, y, valor, style=estilo, alignment=ft.alignment.center)
    except TypeError:
        ancho = len(valor) * size * 0.58
        return cv.Text(x - ancho / 2, y - size * 0.6, valor, style=estilo)


def _flecha_canvas(punta, direccion, color, largo=11.0, semiancho=4.8):
    ux, uy = direccion
    bx, by = punta[0] - ux * largo, punta[1] - uy * largo
    px, py = -uy, ux
    return cv.Path(
        elements=[
            cv.Path.MoveTo(punta[0], punta[1]),
            cv.Path.LineTo(bx + px * semiancho, by + py * semiancho),
            cv.Path.LineTo(bx - px * semiancho, by - py * semiancho),
            cv.Path.Close(),
        ],
        paint=ft.Paint(color=color, style=ft.PaintingStyle.FILL),
    )


def construir_shapes(prims, etiquetas, ox, oy, color_resaltado=AMBAR, es_final_aceptado=False):
    """Convierte la geometría calculada en figuras de flet.canvas."""
    trazo = ft.Paint(color=C_ARISTA, stroke_width=1.8, style=ft.PaintingStyle.STROKE)
    trazo_activo = ft.Paint(color=color_resaltado, stroke_width=3.2, style=ft.PaintingStyle.STROKE)
    trazo_inicial = ft.Paint(color=ACENTO, stroke_width=2.2, style=ft.PaintingStyle.STROKE)

    def P(p):
        return (p[0] + ox, p[1] + oy)

    capa_aristas, capa_aristas_activas = [], []
    capa_nodos, capa_flechas, capa_texto = [], [], []

    for p in prims:
        tipo = p[0]
        if tipo == "linea":
            a, b, activa = P(p[1]), P(p[2]), p[3]
            destino = capa_aristas_activas if activa else capa_aristas
            destino.append(cv.Line(a[0], a[1], b[0], b[1], paint=trazo_activo if activa else trazo))
        elif tipo == "polilinea":
            pts, activa = [P(pt) for pt in p[1]], p[2]
            elementos = [cv.Path.MoveTo(pts[0][0], pts[0][1])]
            for pt in pts[1:]:
                elementos.append(cv.Path.LineTo(pt[0], pt[1]))
            destino = capa_aristas_activas if activa else capa_aristas
            destino.append(cv.Path(elements=elementos, paint=trazo_activo if activa else trazo))
        elif tipo == "flecha":
            activa = p[3]
            capa_flechas.append(
                _flecha_canvas(
                    P(p[1]),
                    p[2],
                    color_resaltado if activa else C_ARISTA,
                    largo=13.0 if activa else 11.0,
                    semiancho=5.6 if activa else 4.8,
                )
            )
        elif tipo == "inicial":
            punta = P(p[1])
            capa_aristas.append(
                cv.Line(punta[0] - 40, punta[1], punta[0] - 6, punta[1], paint=trazo_inicial)
            )
            capa_flechas.append(_flecha_canvas(punta, (1.0, 0.0), ACENTO))
        elif tipo == "estado":
            _, x, y, r, es_ini, es_fin, nombre, fuente, es_activo = p
            x, y = x + ox, y + oy
            if es_activo:
                c_dest = VERDE if (es_final_aceptado and es_fin) else color_resaltado
                relleno = mezclar(c_dest, TARJETA, 0.34)
                borde = c_dest
                grosor = 3.6
                r_halo = r + (9 if es_fin else 4)
                capa_nodos.append(
                    cv.Circle(
                        x, y, r_halo,
                        paint=ft.Paint(
                            color=mezclar(c_dest, LIENZO, 0.45),
                            stroke_width=1.8,
                            style=ft.PaintingStyle.STROKE,
                        ),
                    )
                )
            else:
                relleno = C_NODO_INICIAL if es_ini else (C_NODO_FINAL if es_fin else C_NODO)
                borde = VERDE if es_fin else ACENTO
                grosor = 2.2

            capa_nodos.append(cv.Circle(x, y, r, paint=ft.Paint(color=relleno, style=ft.PaintingStyle.FILL)))
            capa_nodos.append(
                cv.Circle(x, y, r, paint=ft.Paint(color=borde, stroke_width=grosor, style=ft.PaintingStyle.STROKE))
            )
            if es_fin:
                capa_nodos.append(
                    cv.Circle(
                        x, y, r + 5,
                        paint=ft.Paint(color=borde, stroke_width=grosor, style=ft.PaintingStyle.STROKE),
                    )
                )
            capa_nodos.append(_texto_canvas(x, y, nombre, fuente, TEXTO, True))

    fondo_etiqueta = ft.Paint(color=LIENZO, style=ft.PaintingStyle.FILL)
    fondo_etiqueta_activa = ft.Paint(color=mezclar(color_resaltado, LIENZO, 0.22), style=ft.PaintingStyle.FILL)
    borde_etiqueta_activa = ft.Paint(
        color=color_resaltado, stroke_width=1.2, style=ft.PaintingStyle.STROKE
    )
    for (x, y, texto, activa) in etiquetas:
        x, y = x + ox, y + oy
        ancho = len(texto) * 7.0 + 12
        capa_texto.append(
            cv.Rect(
                x - ancho / 2,
                y - 9,
                ancho,
                18,
                border_radius=ft.border_radius.all(5),
                paint=fondo_etiqueta_activa if activa else fondo_etiqueta,
            )
        )
        if activa:
            capa_texto.append(
                cv.Rect(
                    x - ancho / 2,
                    y - 9,
                    ancho,
                    18,
                    border_radius=ft.border_radius.all(5),
                    paint=borde_etiqueta_activa,
                )
            )
        capa_texto.append(
            _texto_canvas(x, y, texto, 12, color_resaltado if activa else C_ETIQUETA, negrita=activa)
        )

    return capa_aristas + capa_aristas_activas + capa_nodos + capa_flechas + capa_texto


class PanelDiagrama:
    """Tarjeta que dibuja un autómata interactivo (arrastrable) y resalta estados/transiciones."""

    def __init__(self, titulo_panel, col=None):
        self.objeto = None
        self.posiciones = {}
        self.radios = {}
        self.lienzo = None
        self._estado_arrastrado = None
        self._desfase_arrastre = (0.0, 0.0)
        self.estados_activos = set()
        self.aristas_activas = set()
        self.color_resaltado = AMBAR
        self.es_final_aceptado = False

        self.txt_badge = ft.Text("", size=11, weight=ft.FontWeight.BOLD)
        self.badge = ft.Container(
            content=self.txt_badge,
            padding=ft.padding.symmetric(horizontal=10, vertical=3),
            border_radius=20,
            visible=False,
        )
        self.txt_meta = ft.Text("", size=12, color=TENUE)
        self.btn_reacomodar = ft.IconButton(
            icon=ft.icons.REFRESH,
            icon_size=16,
            icon_color=TENUE,
            tooltip="Restablecer acomodo",
            visible=False,
            on_click=self._reacomodar,
        )
        self.zona = ft.Container(
            content=self._vacio(),
            bgcolor=LIENZO,
            border=ft.border.all(1, BORDE),
            border_radius=12,
            padding=10,
            alignment=ft.alignment.center,
        )
        cabecera = ft.Row(
            [
                ft.Icon(ft.icons.ACCOUNT_TREE, size=18, color=ACENTO),
                ft.Text(titulo_panel, size=15, weight=ft.FontWeight.BOLD, color=TEXTO),
                self.badge,
                ft.Container(expand=True),
                self.txt_meta,
                self.btn_reacomodar,
            ],
            spacing=8,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )
        self.card = ft.Container(
            content=ft.Column([cabecera, self.zona, self._leyenda()], spacing=12),
            bgcolor=TARJETA,
            border=ft.border.all(1, BORDE),
            border_radius=14,
            padding=18,
            col=col,
        )

    @staticmethod
    def _vacio(mensaje="Carga o genera un autómata para verlo aquí."):
        return ft.Container(
            height=150,
            alignment=ft.alignment.center,
            content=ft.Column(
                [
                    ft.Icon(ft.icons.ACCOUNT_TREE, size=34, color="#3a4560"),
                    ft.Text(mensaje, size=13, color=TENUE),
                ],
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                alignment=ft.MainAxisAlignment.CENTER,
                spacing=8,
            ),
        )

    @staticmethod
    def _leyenda():
        def item(relleno, borde, texto, aro=False):
            marca = ft.Container(
                width=14,
                height=14,
                border_radius=7,
                bgcolor=relleno,
                border=ft.border.all(2, borde),
            )
            if aro:
                marca = ft.Container(
                    content=marca,
                    padding=2,
                    border_radius=10,
                    border=ft.border.all(1.5, borde),
                )
            return ft.Row([marca, ft.Text(texto, size=11, color=TENUE)], spacing=6)

        return ft.Row(
            [
                item(C_NODO_INICIAL, ACENTO, "Estado inicial"),
                item(C_NODO_FINAL, VERDE, "Estado final", aro=True),
                item(mezclar(AMBAR, TARJETA, 0.34), AMBAR, "Estado / transición activa"),
                ft.Text("λ = transición vacía • Arrastra los nodos", size=11, color=TENUE),
            ],
            spacing=18,
            wrap=True,
            run_spacing=6,
        )

    def _actualizar_radios(self, prims):
        self.radios = {
            p[6]: p[3] + (5.0 if p[5] else 0.0)
            for p in prims
            if p[0] == "estado"
        }

    def _al_iniciar_arrastre(self, e):
        if not self.posiciones:
            return
        mx = getattr(e, "local_x", 0.0)
        my = getattr(e, "local_y", 0.0)
        mejor = None
        mejor_dist = math.inf
        for estado, (cx, cy) in self.posiciones.items():
            r = self.radios.get(str(estado), 30.0) + 6.0
            d = math.hypot(mx - cx, my - cy)
            if d <= r and d < mejor_dist:
                mejor = estado
                mejor_dist = d
        if mejor is not None:
            self._estado_arrastrado = mejor
            cx, cy = self.posiciones[mejor]
            self._desfase_arrastre = (mx - cx, my - cy)

    def _al_arrastrar(self, e):
        if self._estado_arrastrado is None or self.objeto is None or self.lienzo is None:
            return
        mx = getattr(e, "local_x", 0.0)
        my = getattr(e, "local_y", 0.0)
        estado = self._estado_arrastrado
        r = self.radios.get(str(estado), 30.0)

        margen_izq = r + (46.0 if estado == self.objeto.estado_inicial else 16.0)
        margen_sup = r + 52.0
        nx = max(margen_izq, mx - self._desfase_arrastre[0])
        ny = max(margen_sup, my - self._desfase_arrastre[1])

        self.posiciones[estado] = (nx, ny)
        self._refrescar_lienzo()

    def _al_soltar(self, _e):
        self._estado_arrastrado = None

    def _refrescar_lienzo(self):
        if self.objeto is None or self.lienzo is None:
            return
        prims, etiquetas, ancho, alto, ox, oy = geometria_diagrama(
            self.objeto,
            self.posiciones,
            estados_activos=self.estados_activos,
            aristas_activas=self.aristas_activas,
        )
        self._actualizar_radios(prims)
        self.lienzo.shapes = construir_shapes(
            prims,
            etiquetas,
            ox,
            oy,
            color_resaltado=self.color_resaltado,
            es_final_aceptado=self.es_final_aceptado,
        )
        self.lienzo.width = ancho
        self.lienzo.height = alto
        self.lienzo.update()

    def resaltar(self, estados_activos=None, aristas_activas=None, color=AMBAR, es_final_aceptado=False):
        """Actualiza el resaltado visual del diagrama sin perder las posiciones manuales."""
        self.estados_activos = set(estados_activos) if estados_activos else set()
        self.aristas_activas = set(aristas_activas) if aristas_activas else set()
        self.color_resaltado = color
        self.es_final_aceptado = es_final_aceptado
        if self.lienzo is not None and self.objeto is not None:
            self._refrescar_lienzo()

    def _reacomodar(self, _e=None):
        if self.objeto is None:
            return
        self.posiciones = {}
        self.mostrar(self.objeto)

    def limpiar(self):
        self.objeto = None
        self.posiciones = {}
        self.radios = {}
        self.lienzo = None
        self._estado_arrastrado = None
        self.estados_activos = set()
        self.aristas_activas = set()
        self.color_resaltado = AMBAR
        self.es_final_aceptado = False
        self.badge.visible = False
        self.btn_reacomodar.visible = False
        self.txt_meta.value = ""
        self.zona.content = self._vacio()

    def mostrar(self, auto, forzar_layout=False):
        conservar_pos = (
            not forzar_layout
            and auto is not None
            and auto is self.objeto
            and bool(self.posiciones)
            and set(auto.estados) == set(self.posiciones.keys())
        )
        pos_previas = dict(self.posiciones) if conservar_pos else {}
        activos_prev = set(self.estados_activos) if conservar_pos else set()
        aristas_prev = set(self.aristas_activas) if conservar_pos else set()
        color_prev = self.color_resaltado if conservar_pos else AMBAR
        final_prev = self.es_final_aceptado if conservar_pos else False

        self.limpiar()
        self.objeto = auto
        if auto is None or not auto.estados:
            return

        self.posiciones = pos_previas
        self.estados_activos = activos_prev
        self.aristas_activas = aristas_prev
        self.color_resaltado = color_prev
        self.es_final_aceptado = final_prev

        tipo = clasificar_automata(auto)
        color = COLOR_TIPO.get(tipo, ACENTO)
        self.txt_badge.value = tipo
        self.txt_badge.color = color
        self.badge.bgcolor = mezclar(color, TARJETA, 0.16)
        self.badge.visible = True
        self.btn_reacomodar.visible = True
        self.txt_meta.value = f"{len(auto.estados)} estados, {contar_transiciones(auto)} transiciones"

        if not CANVAS_DISPONIBLE:
            self.zona.content = self._vacio(
                "Tu versión de Flet no incluye flet.canvas. Actualiza con: pip install -U flet"
            )
            return
        try:
            prims, etiquetas, ancho, alto, ox, oy = geometria_diagrama(
                auto,
                self.posiciones,
                estados_activos=self.estados_activos,
                aristas_activas=self.aristas_activas,
            )
            self._actualizar_radios(prims)
            shapes = construir_shapes(
                prims,
                etiquetas,
                ox,
                oy,
                color_resaltado=self.color_resaltado,
                es_final_aceptado=self.es_final_aceptado,
            )
            self.lienzo = cv.Canvas(shapes=shapes, width=ancho, height=alto)
            detector = ft.GestureDetector(
                content=self.lienzo,
                on_pan_start=self._al_iniciar_arrastre,
                on_pan_update=self._al_arrastrar,
                on_pan_end=self._al_soltar,
            )
            self.zona.content = ft.Row(
                [detector], scroll=ft.ScrollMode.AUTO, alignment=ft.MainAxisAlignment.CENTER
            )
        except Exception as err:
            self.zona.content = self._vacio(f"No se pudo dibujar el autómata: {err}")


# =============================================================================
# APLICACIÓN
# =============================================================================
def main(page: ft.Page):
    page.title = "Simulador de Autómatas Finitos, Expresiones Regulares y Autómatas de Pila"
    page.theme_mode = ft.ThemeMode.DARK
    page.theme = ft.Theme(color_scheme_seed=ACENTO)
    page.dark_theme = ft.Theme(color_scheme_seed=ACENTO)
    page.bgcolor = FONDO
    page.padding = 0
    page.spacing = 0

    BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    UPLOAD_DIR = os.path.join(BASE_DIR, "uploads")
    os.makedirs(UPLOAD_DIR, exist_ok=True)

    # -------------------------------------------------------------------------
    # ESTADO DE LA SESIÓN
    # -------------------------------------------------------------------------
    automata_actual = Automata()
    automata_sin_lambda_convertido = None
    afd_convertido = None
    afd_minimo_convertido = None
    afn_thompson_generado = None
    resultados_lote_actual = []
    nombre_archivo_lote_actual = ""
    resultado_op1_actual = {}
    vista_actual = "editor"

    # Estado de Autómata de Pila (Ejercicio 2)
    pda_actual: AutomataPila = EJEMPLOS_PDA["anbn_final"][1]()
    resultado_sim_pda = None
    indice_recorrido_pda = 0
    indice_paso_pda = 0
    resultado_gic_actual = None
    # Estado de Máquina de Turing (Práctica 8)
    mt_actual: MaquinaTuring = EJEMPLOS_MT["anbn"][1]()
    resultado_sim_mt = None
    indice_paso_mt = 0
    # -------------------------------------------------------------------------
    # COMPONENTES: Definición y archivos
    # -------------------------------------------------------------------------
    txt_status_carga = ft.Text("", size=14, weight=ft.FontWeight.BOLD)
    txt_definicion_formal = ft.Text(
        "No hay autómata cargado.", size=14, selectable=True, color=TEXTO
    )
    data_table_transiciones = estilo_tabla(
        ft.DataTable(columns=[ft.DataColumn(ft.Text("Estado"))], rows=[])
    )

    # -------------------------------------------------------------------------
    # COMPONENTES: Simulación estándar (paso a paso gráfica e interactiva)
    # -------------------------------------------------------------------------
    pasos_sim_grafica = []
    indice_paso_sim = 0

    input_cadena_simular = campo("Cadena a simular (deja vacío para λ)", width=300)
    txt_resultado_simulacion = ft.Text("", size=16, weight=ft.FontWeight.BOLD)
    txt_info_paso_sim = ft.Text("", size=13, color=TENUE, font_family="Consolas")
    row_progreso_cadena = ft.Row(wrap=True, spacing=4, run_spacing=6)
    list_pasos_simulacion = ft.ListView(spacing=5, padding=10, auto_scroll=True, height=220)

    btn_paso_anterior = boton_secundario(
        "Anterior", ft.icons.SKIP_PREVIOUS, disabled=True
    )
    btn_paso_siguiente = boton_primario(
        "Siguiente", ft.icons.SKIP_NEXT, disabled=True
    )
    btn_paso_reiniciar = boton_secundario(
        "Reiniciar", ft.icons.REPLAY, disabled=True
    )

    # -------------------------------------------------------------------------
    # COMPONENTES: 2.1 Cerradura λ y simulación directa
    # -------------------------------------------------------------------------
    dropdown_estado_cerradura = ft.Dropdown(
        label="Seleccionar estado",
        width=200,
        options=[],
        border_radius=10,
        border_color=BORDE,
        focused_border_color=ACENTO,
        filled=True,
        bgcolor=TARJETA_2,
        text_size=14,
    )
    txt_resultado_cerradura = ft.Text("", size=15, weight=ft.FontWeight.BOLD)
    input_cadena_directa = campo("Cadena a simular en AFN-λ", width=300)
    txt_resultado_simulacion_directa = ft.Text("", size=16, weight=ft.FontWeight.BOLD)
    data_table_pasos_directos = estilo_tabla(
        ft.DataTable(
            columns=[
                ft.DataColumn(ft.Text("Paso")),
                ft.DataColumn(ft.Text("Símbolo")),
                ft.DataColumn(ft.Text("Activos (Antes CL)")),
                ft.DataColumn(ft.Text("Activos (Después CL)")),
                ft.DataColumn(ft.Text("Detalle")),
            ],
            rows=[],
        )
    )

    # -------------------------------------------------------------------------
    # COMPONENTES: 2.2 AFN-λ → AFN
    # -------------------------------------------------------------------------
    txt_info_conversion_lambda = ft.Text("", size=14, selectable=True)
    txt_explicacion_paso_a_paso_22 = ft.Text("", size=13, selectable=True, font_family="Consolas")
    data_table_pasos_eliminacion = estilo_tabla(
        ft.DataTable(
            columns=[
                ft.DataColumn(ft.Text("Estado (q)")),
                ft.DataColumn(ft.Text("Símbolo (a)")),
                ft.DataColumn(ft.Text("1. CL(q)")),
                ft.DataColumn(ft.Text("2. δ(CL(q), a)")),
                ft.DataColumn(ft.Text("3. δ'(q, a) = CL(...)")),
            ],
            rows=[],
        )
    )
    data_table_afn_sin_lambda = estilo_tabla(
        ft.DataTable(columns=[ft.DataColumn(ft.Text("Estado"))], rows=[])
    )

    def descargar_afn_sin_lambda_click(e):
        nonlocal automata_sin_lambda_convertido

        if not automata_sin_lambda_convertido:
            txt_info_conversion_lambda.value = " Primero realiza la eliminación de transiciones lambda."
            txt_info_conversion_lambda.color = AMBAR
            page.update()
            return

        try:
            contador = 1
            nombre_archivo = f"afn_sin_lambda_{contador}.jff"
            ruta_jff = os.path.join(UPLOAD_DIR, nombre_archivo)

            while os.path.exists(ruta_jff):
                contador += 1
                nombre_archivo = f"afn_sin_lambda_{contador}.jff"
                ruta_jff = os.path.join(UPLOAD_DIR, nombre_archivo)

            AutomataExporter.a_jff(automata_sin_lambda_convertido, ruta_jff)

            txt_info_conversion_lambda.value = f":) AFN sin λ exportado en: {ruta_jff}"
            txt_info_conversion_lambda.color = VERDE
        except Exception as err:
            txt_info_conversion_lambda.value = f":( Error al guardar AFN sin λ: {err}"
            txt_info_conversion_lambda.color = ROJO

        page.update()

    btn_descargar_afn_sin_lambda = ft.OutlinedButton(
        "Descargar AFN sin λ (.jff)",
        icon=ft.icons.DOWNLOAD,
        disabled=True,
        on_click=descargar_afn_sin_lambda_click,
    )

    # -------------------------------------------------------------------------
    # COMPONENTES: 2.3 AFN → AFD
    # -------------------------------------------------------------------------
    txt_info_afd = ft.Text("", size=14, selectable=True)
    txt_mapeo_subconjuntos = ft.Text("", size=13, selectable=True, font_family="Consolas")
    data_table_afd = estilo_tabla(
        ft.DataTable(columns=[ft.DataColumn(ft.Text("Estado AFD"))], rows=[])
    )

    def descargar_afd_subconjuntos_click(e):
        nonlocal afd_convertido

        if not afd_convertido:
            txt_info_afd.value = " Primero realiza la conversión de AFN a AFD."
            txt_info_afd.color = AMBAR
            page.update()
            return

        try:
            contador = 1
            nombre_archivo = f"afd_subconjuntos_{contador}.jff"
            ruta_jff = os.path.join(UPLOAD_DIR, nombre_archivo)

            while os.path.exists(ruta_jff):
                contador += 1
                nombre_archivo = f"afd_subconjuntos_{contador}.jff"
                ruta_jff = os.path.join(UPLOAD_DIR, nombre_archivo)

            AutomataExporter.a_jff(afd_convertido, ruta_jff)

            txt_info_afd.value = f":) AFD exportado en: {ruta_jff}"
            txt_info_afd.color = VERDE
        except Exception as err:
            txt_info_afd.value = f":( Error al guardar AFD: {err}"
            txt_info_afd.color = ROJO

        page.update()

    btn_descargar_afd_subconjuntos = ft.OutlinedButton(
        "Descargar AFD (.jff)",
        icon=ft.icons.DOWNLOAD,
        disabled=True,
        on_click=descargar_afd_subconjuntos_click,
    )

    # -------------------------------------------------------------------------
    # COMPONENTES: 2.4 Minimización
    # -------------------------------------------------------------------------
    txt_info_minimizacion = ft.Text("", size=14, selectable=True)
    txt_particiones_historial = ft.Text("", size=13, selectable=True, font_family="Consolas")
    data_table_afd_minimo = estilo_tabla(
        ft.DataTable(columns=[ft.DataColumn(ft.Text("Clase"))], rows=[])
    )

    def descargar_afd_minimo_click(e):
        nonlocal afd_minimo_convertido

        if not afd_minimo_convertido:
            txt_info_minimizacion.value = " Primero realiza la minimización del AFD."
            txt_info_minimizacion.color = AMBAR
            page.update()
            return

        try:
            contador = 1
            nombre_archivo = f"afd_minimo_{contador}.jff"
            ruta_jff = os.path.join(UPLOAD_DIR, nombre_archivo)

            while os.path.exists(ruta_jff):
                contador += 1
                nombre_archivo = f"afd_minimo_{contador}.jff"
                ruta_jff = os.path.join(UPLOAD_DIR, nombre_archivo)

            AutomataExporter.a_jff(afd_minimo_convertido, ruta_jff)

            txt_info_minimizacion.value = f":) AFD Minimizado exportado en: {ruta_jff}"
            txt_info_minimizacion.color = VERDE
        except Exception as err:
            txt_info_minimizacion.value = f":( Error al guardar AFD Minimizado: {err}"
            txt_info_minimizacion.color = ROJO

        page.update()

    btn_descargar_afd_minimo = ft.OutlinedButton(
        "Descargar AFD Minimizado (.jff)",
        icon=ft.icons.DOWNLOAD,
        disabled=True,
        on_click=descargar_afd_minimo_click,
    )

    # -------------------------------------------------------------------------
    # COMPONENTES: 2.5 Validación en lote
    # -------------------------------------------------------------------------
    txt_status_lote = ft.Text("", size=14, weight=ft.FontWeight.BOLD)
    data_table_lote = estilo_tabla(
        ft.DataTable(
            columns=[
                ft.DataColumn(ft.Text("Línea")),
                ft.DataColumn(ft.Text("Cadena")),
                ft.DataColumn(ft.Text("Resultado")),
                ft.DataColumn(ft.Text("Estados Activos Finales")),
            ],
            rows=[],
        )
    )
    btn_guardar_reporte_lote = boton_secundario(
        "Generar informe (.txt)", ft.icons.SUMMARIZE, disabled=True
    )

    # -------------------------------------------------------------------------
    # COMPONENTES: P4 ER → AFN-λ (Thompson)
    # -------------------------------------------------------------------------
    def descargar_afn_thompson_click(e):
        nonlocal afn_thompson_generado

        if not afn_thompson_generado:
            txt_status_regex.value = " Primero construye una Expresión Regular válida."
            txt_status_regex.color = AMBAR
            page.update()
            return

        try:
            contador = 1
            nombre_archivo = f"thompson_afn_{contador}.jff"
            ruta_jff = os.path.join(UPLOAD_DIR, nombre_archivo)

            while os.path.exists(ruta_jff):
                contador += 1
                nombre_archivo = f"thompson_afn_{contador}.jff"
                ruta_jff = os.path.join(UPLOAD_DIR, nombre_archivo)

            AutomataExporter.a_jff(afn_thompson_generado, ruta_jff)

            txt_status_regex.value = f":) Archivo guardado en: {ruta_jff}"
            txt_status_regex.color = VERDE
        except Exception as err:
            txt_status_regex.value = f":( Error al guardar archivo: {err}"
            txt_status_regex.color = ROJO

        page.update()

    input_regex = campo(
        "Expresión regular (ej. (a|b)*abb)",
        width=400,
        hint_text="Operadores válidos: |, +, *, (), .",
    )
    txt_status_regex = ft.Text(
        "", size=14, weight=ft.FontWeight.BOLD, font_family="Consolas", selectable=True
    )
    txt_pasos_thompson = ft.Text("", size=13, selectable=True, font_family="Consolas")
    data_table_thompson = estilo_tabla(
        ft.DataTable(columns=[ft.DataColumn(ft.Text("Estado"))], rows=[])
    )

    btn_cargar_en_p3 = boton_secundario(
        "Cargar AFN-λ en el simulador", ft.icons.PLAY_FOR_WORK, disabled=True
    )
    btn_descargar_jff = ft.OutlinedButton(
        "Descargar AFN-λ (.jff)",
        icon=ft.icons.DOWNLOAD,
        disabled=True,
        on_click=descargar_afn_thompson_click,
    )

    # -------------------------------------------------------------------------
    # COMPONENTES: P4 Autómata → ER
    # -------------------------------------------------------------------------
    txt_status_ej3 = ft.Text("", size=14, weight=ft.FontWeight.BOLD)
    txt_resultado_regex_final = ft.Text(
        "", size=16, weight=ft.FontWeight.BOLD, selectable=True, font_family="Consolas"
    )
    txt_historial_eliminacion = ft.Text("", size=13, selectable=True, font_family="Consolas")

    # -------------------------------------------------------------------------
    # COMPONENTES: Operaciones avanzadas
    # -------------------------------------------------------------------------
    input_cadena_ops = campo("Cadena de entrada (ej. abba)", width=300)
    txt_status_ops = ft.Text("", size=14, weight=ft.FontWeight.BOLD)
    col_resultado_ops = ft.Column(spacing=16)

    input_alfabeto_cerradura = campo("Alfabeto Σ (ej. a, b)", width=200, value="a, b")
    input_longitud_max = campo("Longitud máxima (n)", width=170, value="3")
    col_resultado_cerradura = ft.Column(spacing=16)

    # -------------------------------------------------------------------------
    # COMPONENTES: paneles de diagrama (solo visualización)
    # -------------------------------------------------------------------------
    mitad = {"xs": 12, "xl": 6}
    panel_def = PanelDiagrama("Diagrama del autómata")
    panel_sim = PanelDiagrama("Diagrama del autómata")
    panel_cl = PanelDiagrama("Diagrama del autómata")
    panel_22_orig = PanelDiagrama("Original", col=mitad)
    panel_22_res = PanelDiagrama("Resultado", col=mitad)
    panel_23_orig = PanelDiagrama("Original", col=mitad)
    panel_23_res = PanelDiagrama("Resultado", col=mitad)
    panel_24_orig = PanelDiagrama("Original", col=mitad)
    panel_24_res = PanelDiagrama("Resultado", col=mitad)
    panel_thompson = PanelDiagrama("AFN-λ generado")
    panel_er = PanelDiagrama("Diagrama del autómata")

    # Paneles reutilizados para Autómata de Pila, Gramática -> AP y Máquina de Turing
    panel_pda_def = PanelDiagrama("Diagrama del Autómata de Pila")
    panel_pda_sim = PanelDiagrama("Diagrama del Autómata de Pila (Simulación)")
    panel_gic_pda = PanelDiagrama("Diagrama del Autómata de Pila generado desde la GIC")
    panel_mt_def = PanelDiagrama("Diagrama de la Máquina de Turing (1 cinta)")

    # Paneles que siempre muestran el autómata cargado (se redibujan al entrar a la vista)
    panel_mt_def = PanelDiagrama("Diagrama de la Máquina de Turing (1 cinta)")
    panel_mt_sim = PanelDiagrama("Diagrama de la Máquina de Turing (Simulación)")

    paneles_por_vista = {
        "editor": [panel_def],
        "simulacion": [panel_sim],
        "cerradura": [panel_cl],
        "lambda": [panel_22_orig],
        "afd": [panel_23_orig],
        "a_regex": [panel_er],
        "pila_def": [panel_pda_def],
        "pila_sim": [panel_pda_sim],
        "gic_pda": [panel_gic_pda],
        "mt_def": [panel_mt_def],
        "mt_sim": [panel_mt_sim],
    }

    def sincronizar_paneles():
        for panel in paneles_por_vista.get(vista_actual, []):
            if vista_actual in ("pila_def", "pila_sim"):
                objetivo = pda_actual
            elif vista_actual == "gic_pda":
                objetivo = resultado_gic_actual.pda if resultado_gic_actual else None
            elif vista_actual in ("mt_def", "mt_sim"):
                objetivo = mt_actual
            else:
                objetivo = automata_actual
            if panel.objeto is not objetivo:
                panel.mostrar(objetivo)
    # =========================================================================
    # ACTUALIZACIÓN DE VISTAS
    # =========================================================================
    def actualizar_resumen_superior():
        try:
            tipo = clasificar_automata(automata_actual)
        except Exception:
            tipo = None
        if not tipo:
            txt_resumen.value = "Sin autómata"
            punto_resumen.bgcolor = TENUE
        else:
            txt_resumen.value = f"{tipo}, {len(automata_actual.estados)} estados"
            punto_resumen.bgcolor = COLOR_TIPO.get(tipo, ACENTO)

    def actualizar_vistas_definicion():
        if not automata_actual.estados:
            txt_definicion_formal.value = "Autómata vacío."
            data_table_transiciones.columns = [ft.DataColumn(ft.Text("Estado"))]
            data_table_transiciones.rows = []
            dropdown_estado_cerradura.options = []
            dropdown_estado_cerradura.value = None
            sincronizar_paneles()
            actualizar_resumen_superior()
            page.update()
            return

        finales = obtener_finales(automata_actual)
        txt_definicion_formal.value = (
            "Definición Formal:\n"
            f"• Q = {formatear_conjunto(automata_actual.estados)}\n"
            f"• Σ = {formatear_conjunto(automata_actual.alfabeto)}\n"
            f"• q0 = {automata_actual.estado_inicial}\n"
            f"• F = {formatear_conjunto(finales)}"
        )

        llenar_tabla_transiciones(data_table_transiciones, automata_actual)

        estados_ordenados = sorted(automata_actual.estados, key=clave_estado)
        dropdown_estado_cerradura.options = [ft.dropdown.Option(est) for est in estados_ordenados]
        dropdown_estado_cerradura.value = estados_ordenados[0]

        sincronizar_paneles()
        actualizar_resumen_superior()
        page.update()

    def limpiar_resultados():
        """Borra resultados de la sesión anterior (se llama al cargar un autómata nuevo)."""
        nonlocal automata_sin_lambda_convertido, afd_convertido, afd_minimo_convertido
        nonlocal resultados_lote_actual, nombre_archivo_lote_actual
        nonlocal pasos_sim_grafica, indice_paso_sim
        pasos_sim_grafica = []
        indice_paso_sim = 0
        txt_info_paso_sim.value = ""
        row_progreso_cadena.controls.clear()
        btn_paso_anterior.disabled = True
        btn_paso_siguiente.disabled = True
        btn_paso_reiniciar.disabled = True
        panel_sim.resaltar()
        automata_sin_lambda_convertido = None
        afd_convertido = None
        afd_minimo_convertido = None
        resultados_lote_actual = []
        nombre_archivo_lote_actual = ""

        list_pasos_simulacion.controls.clear()
        txt_resultado_simulacion.value = ""
        txt_resultado_cerradura.value = ""
        txt_resultado_simulacion_directa.value = ""
        data_table_pasos_directos.rows = []
        txt_info_conversion_lambda.value = ""
        txt_explicacion_paso_a_paso_22.value = ""
        data_table_afn_sin_lambda.rows = []
        data_table_pasos_eliminacion.rows = []
        txt_info_afd.value = ""
        txt_mapeo_subconjuntos.value = ""
        data_table_afd.rows = []
        txt_info_minimizacion.value = ""
        txt_particiones_historial.value = ""
        data_table_afd_minimo.rows = []
        txt_status_lote.value = ""
        data_table_lote.rows = []
        btn_guardar_reporte_lote.disabled = True
        txt_status_ej3.value = ""
        txt_resultado_regex_final.value = ""
        txt_historial_eliminacion.value = ""
        for panel in (panel_22_res, panel_23_res, panel_24_orig, panel_24_res):
            panel.limpiar()

    def avisar_sin_automata(control):
        control.value = " Primero carga o define un autómata."
        control.color = AMBAR
        page.update()

    # =========================================================================
    # ARCHIVOS: carga, guardado y lote
    # =========================================================================
    def resolver_ruta_archivo(nombre_archivo):
        rutas = [
            os.path.join(UPLOAD_DIR, nombre_archivo),
            os.path.join("/app", "uploads", nombre_archivo),
            os.path.join(BASE_DIR, "src", "uploads", nombre_archivo),
            os.path.join(BASE_DIR, nombre_archivo),
        ]
        for ruta in rutas:
            if os.path.exists(ruta):
                return ruta

        for root_dir in (UPLOAD_DIR, BASE_DIR):
            if os.path.exists(root_dir):
                for root, _, files in os.walk(root_dir):
                    if nombre_archivo in files:
                        return os.path.join(root, nombre_archivo)
        return None

    def procesar_lote_desde_txt(ruta_servidor, nombre_archivo):
        nonlocal resultados_lote_actual, nombre_archivo_lote_actual

        if not automata_actual.estados:
            txt_status_lote.value = " Primero carga un autómata antes de validar cadenas."
            txt_status_lote.color = AMBAR
            txt_status_carga.value = txt_status_lote.value
            txt_status_carga.color = AMBAR
            return

        with open(ruta_servidor, "r", encoding="utf-8") as f:
            contenido = f.read()

        nombre_archivo_lote_actual = nombre_archivo
        resultados_lote_actual = ValidadorLote.validar_cadenas_desde_texto(
            automata_actual, contenido
        )

        filas = []
        aceptadas = 0
        for res in resultados_lote_actual:
            color = VERDE if res["es_aceptada"] else ROJO
            if res["es_aceptada"]:
                aceptadas += 1
            filas.append(
                ft.DataRow(
                    cells=[
                        ft.DataCell(ft.Text(str(res["linea"]))),
                        ft.DataCell(ft.Text(res["cadena"])),
                        ft.DataCell(ft.Text(res["resultado"], color=color, weight=ft.FontWeight.BOLD)),
                        ft.DataCell(ft.Text(res["estados_finales_alcanzados"])),
                    ]
                )
            )

        data_table_lote.rows = filas
        btn_guardar_reporte_lote.disabled = False

        txt_status_lote.value = (
            f":) Lote validado: {len(resultados_lote_actual)} cadenas procesadas "
            f"({aceptadas} aceptadas, {len(resultados_lote_actual) - aceptadas} rechazadas)"
        )
        txt_status_lote.color = VERDE
        txt_status_carga.value = f":) Lote cargado: {nombre_archivo}"
        txt_status_carga.color = VERDE

    def al_cargar_completado(e: ft.FilePickerUploadEvent):
        nonlocal automata_actual

        if e.error:
            txt_status_carga.value = f":( Error de transferencia: {e.error}"
            txt_status_carga.color = ROJO
            page.update()
            return

        if e.progress is not None and e.progress < 1:
            return

        try:
            ruta_servidor = resolver_ruta_archivo(e.file_name)
            if not ruta_servidor:
                raise FileNotFoundError(f"No se encontró el archivo '{e.file_name}' en el servidor.")

            nombre = e.file_name.lower()
            if nombre.endswith((".jff", ".xml", ".json")):
                automata_actual = AutomataParser.cargar_desde_archivo(ruta_servidor)
                limpiar_resultados()
                actualizar_vistas_definicion()
                txt_status_carga.value = f":) Autómata cargado exitosamente: {e.file_name}"
                txt_status_carga.color = VERDE
            elif nombre.endswith(".txt"):
                procesar_lote_desde_txt(ruta_servidor, e.file_name)
            else:
                raise ValueError("Formato no soportado (usa .jff, .xml, .json o .txt).")
        except Exception as err:
            txt_status_carga.value = f":( Error al procesar el archivo: {err}"
            txt_status_carga.color = ROJO

        page.update()

    def al_seleccionar_archivo(e: ft.FilePickerResultEvent):
        if not e.files:
            return

        archivo = e.files[0]
        upload_url = page.get_upload_url(archivo.name, 600)

        txt_status_carga.value = f"⏳ Transfiriendo {archivo.name}..."
        txt_status_carga.color = ACENTO
        page.update()

        file_picker_abrir.upload(
            [ft.FilePickerUploadFile(name=archivo.name, upload_url=upload_url, method="PUT")]
        )

    def al_guardar_archivo(e: ft.FilePickerResultEvent):
        try:
            automata_a_exportar = getattr(page, "automata_resultado", None) or automata_actual

            if not automata_a_exportar:
                txt_status_carga.value = ":( Genera un autómata desde una ER primero para poder guardarlo."
                txt_status_carga.color = ROJO
                page.update()
                return

            if e.path:
                ruta_destino = e.path
                if ruta_destino.endswith((".jff", ".xml")):
                    AutomataExporter.a_jff(automata_a_exportar, ruta_destino)
                else:
                    if not ruta_destino.endswith(".json"):
                        ruta_destino += ".json"
                    AutomataExporter.a_json(automata_a_exportar, ruta_destino)

                txt_status_carga.value = f":) Autómata guardado en: {ruta_destino}"
                txt_status_carga.color = VERDE

        except Exception as err:
            txt_status_carga.value = f":( Error al guardar archivo: {err}"
            txt_status_carga.color = ROJO

    def generar_informe_lote(e):
        if not resultados_lote_actual:
            txt_status_lote.value = " No hay resultados de lote para exportar."
            txt_status_lote.color = AMBAR
            page.update()
            return

        try:
            ruta_informe = os.path.join(UPLOAD_DIR, "informe_validacion_cadenas.txt")
            contenido = ValidadorLote.generar_reporte_texto(
                nombre_archivo_lote_actual, resultados_lote_actual
            )
            with open(ruta_informe, "w", encoding="utf-8") as f:
                f.write(contenido)

            txt_status_lote.value = f":) Informe generado correctamente en: {ruta_informe}"
            txt_status_lote.color = VERDE
        except Exception as err:
            txt_status_lote.value = f":( Error al escribir el informe: {err}"
            txt_status_lote.color = ROJO

        page.update()

    btn_guardar_reporte_lote.on_click = generar_informe_lote

    file_picker_abrir = ft.FilePicker(on_result=al_seleccionar_archivo, on_upload=al_cargar_completado)
    file_picker_guardar = ft.FilePicker(on_result=al_guardar_archivo)
    page.overlay.append(file_picker_abrir)
    page.overlay.append(file_picker_guardar)

    def al_cargar_mt_jff_completado(e: ft.FilePickerUploadEvent):
        nonlocal mt_actual
        if e.error:
            txt_status_mt_def.value = f":( Error al subir archivo .jff: {e.error}"
            txt_status_mt_def.color = ROJO
            page.update()
            return
        if e.progress is not None and e.progress < 1:
            return

        try:
            ruta_servidor = resolver_ruta_archivo(e.file_name)
            if not ruta_servidor:
                raise FileNotFoundError(f"No se encontró '{e.file_name}' en el servidor.")
            if not e.file_name.lower().endswith(".jff"):
                raise ValueError("Solo se permiten archivos .jff de JFLAP para la Máquina de Turing.")

            blanco_actual = (input_mt_blanco.value or "□").strip() or "□"
            mt_actual = MaquinaTuring.cargar_desde_jff(ruta_servidor, simbolo_blanco=blanco_actual)
            _limpiar_sim_mt()
            actualizar_vista_mt_definicion(forzar_layout=True)
            txt_status_mt_def.value = f":) Máquina de Turing importada desde JFLAP: {e.file_name}"
            txt_status_mt_def.color = VERDE
        except Exception as err:
            txt_status_mt_def.value = f":( Error al importar .jff: {err}"
            txt_status_mt_def.color = ROJO
        page.update()

    def al_seleccionar_mt_jff(e: ft.FilePickerResultEvent):
        if not e.files:
            return
        archivo = e.files[0]
        upload_url = page.get_upload_url(archivo.name, 600)
        txt_status_mt_def.value = f"⏳ Transfiriendo {archivo.name}..."
        txt_status_mt_def.color = ACENTO
        page.update()
        file_picker_mt_jff.upload(
            [ft.FilePickerUploadFile(name=archivo.name, upload_url=upload_url, method="PUT")]
        )

    file_picker_mt_jff = ft.FilePicker(
        on_result=al_seleccionar_mt_jff,
        on_upload=al_cargar_mt_jff_completado,
    )
    page.overlay.append(file_picker_mt_jff)

    def abrir_dialogo_mt_jff(_=None):
        file_picker_mt_jff.pick_files(allowed_extensions=["jff"], allow_multiple=False)

    def abrir_dialogo_abrir(_=None):
        file_picker_abrir.pick_files(
            allowed_extensions=["jff", "json", "xml", "txt"], allow_multiple=False
        )

    def abrir_dialogo_lote(_=None):
        file_picker_abrir.pick_files(allowed_extensions=["txt"], allow_multiple=False)

    def abrir_dialogo_guardar(_=None):
        file_picker_guardar.save_file(
            allowed_extensions=["jff", "json", "xml"], file_name="automata.json"
        )

    # =========================================================================
    # SIMULACIÓN ESTÁNDAR (AFD / AFN / AFN-λ)
    # =========================================================================
    def _cerradura_lambda_con_aristas(auto, estados_base):
        visitados = set(estados_base)
        cola = list(estados_base)
        aristas_lambda = set()
        while cola:
            u = cola.pop(0)
            for v in _destinos_de(auto, u, "λ"):
                aristas_lambda.add((u, v))
                if v not in visitados:
                    visitados.add(v)
                    cola.append(v)
        return visitados, aristas_lambda

    def _construir_traza_grafica(auto, cadena):
        finales = set(obtener_finales(auto))
        activos_0, aristas_0 = _cerradura_lambda_con_aristas(auto, {auto.estado_inicial})
        traza = [
            {
                "paso": 0,
                "simbolo": None,
                "leido": "",
                "restante": cadena,
                "estados_activos": activos_0,
                "aristas_activas": aristas_0,
                "aceptada": bool(activos_0 & finales),
            }
        ]

        actuales = activos_0
        for idx, simbolo in enumerate(cadena, 1):
            alcanzados = set()
            aristas_usadas = set()
            for u in actuales:
                for v in _destinos_de(auto, u, simbolo):
                    alcanzados.add(v)
                    aristas_usadas.add((u, v))

            cerradura, aristas_cl = _cerradura_lambda_con_aristas(auto, alcanzados)
            aristas_usadas |= aristas_cl
            actuales = cerradura

            traza.append(
                {
                    "paso": idx,
                    "simbolo": simbolo,
                    "leido": cadena[:idx],
                    "restante": cadena[idx:],
                    "estados_activos": actuales,
                    "aristas_activas": aristas_usadas,
                    "aceptada": bool(actuales & finales),
                }
            )
        return traza

    def _renderizar_cinta_cadena(paso_obj, cadena_completa):
        fichas = [ft.Text("Cadena:", size=13, color=TENUE, weight=ft.FontWeight.BOLD)]
        if cadena_completa == "":
            fichas.append(ficha("λ (cadena vacía)", ACENTO))
            row_progreso_cadena.controls = fichas
            return

        leido = paso_obj["leido"]
        restante = paso_obj["restante"]
        if not leido:
            fichas.append(ficha("∅ (nada leído aún)", TENUE))
        else:
            if len(leido) > 1:
                fichas.append(ficha(f"Leído: {leido[:-1]}", VERDE))
            fichas.append(ficha(f"Actual: '{leido[-1]}'", AMBAR))

        if restante:
            fichas.append(ficha(f"Por leer: {restante}", TENUE))
        else:
            fichas.append(ficha("Fin de cadena", ACENTO))

        row_progreso_cadena.controls = fichas

    def actualizar_vista_paso_simulacion():
        if not pasos_sim_grafica:
            return
        total_pasos = len(pasos_sim_grafica) - 1
        paso = pasos_sim_grafica[indice_paso_sim]
        cadena = paso["leido"] + paso["restante"]
        activos = paso["estados_activos"]
        aristas = paso["aristas_activas"]
        es_ultimo = indice_paso_sim == total_pasos

        btn_paso_anterior.disabled = indice_paso_sim <= 0
        btn_paso_siguiente.disabled = indice_paso_sim >= total_pasos
        btn_paso_reiniciar.disabled = False

        _renderizar_cinta_cadena(paso, cadena)

        activos_txt = formatear_conjunto(activos) if activos else "∅ (sin transición)"
        txt_info_paso_sim.value = (
            f"Paso {indice_paso_sim} de {total_pasos}  |  "
            f"Leído: '{paso['leido'] or 'λ'}'  |  "
            f"Estados activos: {activos_txt}"
        )

        if es_ultimo:
            if paso["aceptada"]:
                txt_resultado_simulacion.value = f"¡CADENA ACEPTADA! ('{cadena or 'λ'}')"
                txt_resultado_simulacion.color = VERDE
            else:
                txt_resultado_simulacion.value = f"CADENA RECHAZADA ('{cadena or 'λ'}')"
                txt_resultado_simulacion.color = ROJO
        else:
            txt_resultado_simulacion.value = (
                f"Simulación en curso… ({indice_paso_sim}/{total_pasos} símbolos leídos)"
            )
            txt_resultado_simulacion.color = AMBAR

        list_pasos_simulacion.controls.clear()
        for idx, p in enumerate(pasos_sim_grafica):
            est_str = formatear_conjunto(p["estados_activos"]) if p["estados_activos"] else "∅"
            if p["simbolo"] is None:
                desc = f"Paso 0: inicio → CL(q0) = {est_str}"
            else:
                desc = f"Paso {p['paso']}: '{p['simbolo']}' (leído '{p['leido']}') → {est_str}"
            es_actual = idx == indice_paso_sim
            list_pasos_simulacion.controls.append(
                ft.Text(
                    ("▶ " if es_actual else "  ") + desc,
                    size=13,
                    font_family="Consolas",
                    weight=ft.FontWeight.BOLD if es_actual else ft.FontWeight.NORMAL,
                    color=AMBAR if es_actual else TENUE,
                )
            )

        panel_sim.resaltar(
            estados_activos=activos,
            aristas_activas=aristas,
            color=AMBAR,
            es_final_aceptado=es_ultimo and paso["aceptada"],
        )
        page.update()

    def ejecutar_simulacion(e=None):
        nonlocal pasos_sim_grafica, indice_paso_sim
        cadena = (input_cadena_simular.value or "").strip()

        if not automata_actual.estados or not automata_actual.estado_inicial:
            avisar_sin_automata(txt_resultado_simulacion)
            return

        try:
            pasos_sim_grafica = _construir_traza_grafica(automata_actual, cadena)
            indice_paso_sim = 0
            if panel_sim.objeto is not automata_actual:
                panel_sim.mostrar(automata_actual)
            actualizar_vista_paso_simulacion()
        except Exception as err:
            txt_resultado_simulacion.value = f":( Error durante la simulación: {err}"
            txt_resultado_simulacion.color = ROJO
            page.update()

    def paso_anterior_click(e):
        nonlocal indice_paso_sim
        if indice_paso_sim > 0:
            indice_paso_sim -= 1
            actualizar_vista_paso_simulacion()

    def paso_siguiente_click(e):
        nonlocal indice_paso_sim
        if indice_paso_sim < len(pasos_sim_grafica) - 1:
            indice_paso_sim += 1
            actualizar_vista_paso_simulacion()

    def paso_reiniciar_click(e):
        nonlocal indice_paso_sim
        if pasos_sim_grafica:
            indice_paso_sim = 0
            actualizar_vista_paso_simulacion()

    btn_paso_anterior.on_click = paso_anterior_click
    btn_paso_siguiente.on_click = paso_siguiente_click
    btn_paso_reiniciar.on_click = paso_reiniciar_click

    # =========================================================================
    # 2.1 CERRADURA λ Y SIMULACIÓN DIRECTA
    # =========================================================================
    def calcular_cerradura_individual(e):
        estado_sel = dropdown_estado_cerradura.value
        if not estado_sel:
            txt_resultado_cerradura.value = " Selecciona un estado."
            txt_resultado_cerradura.color = AMBAR
            page.update()
            return

        try:
            cerradura = CerraduraLambdaSimulador.calcular_cerradura_estado(automata_actual, estado_sel)
            txt_resultado_cerradura.value = f"CL({estado_sel}) = {formatear_conjunto(cerradura)}"
            txt_resultado_cerradura.color = VERDE
        except Exception as err:
            txt_resultado_cerradura.value = f":( Error: {err}"
            txt_resultado_cerradura.color = ROJO
        page.update()

    def ejecutar_simulacion_directa(e):
        data_table_pasos_directos.rows = []
        cadena = (input_cadena_directa.value or "").strip()

        if not automata_actual.estados or not automata_actual.estado_inicial:
            avisar_sin_automata(txt_resultado_simulacion_directa)
            return

        try:
            es_valida, historial = CerraduraLambdaSimulador.simular_directo_paso_a_paso(
                automata_actual, cadena
            )
        except Exception as err:
            txt_resultado_simulacion_directa.value = f":( Error durante la simulación: {err}"
            txt_resultado_simulacion_directa.color = ROJO
            page.update()
            return

        data_table_pasos_directos.rows = [
            ft.DataRow(
                cells=[
                    ft.DataCell(ft.Text(str(p.get("paso", "")))),
                    ft.DataCell(ft.Text(str(p.get("simbolo", "")))),
                    ft.DataCell(ft.Text(str(p.get("activos_antes", "")))),
                    ft.DataCell(ft.Text(str(p.get("activos_despues", "")))),
                    ft.DataCell(ft.Text(str(p.get("descripcion", "")))),
                ]
            )
            for p in historial
        ]

        if es_valida:
            txt_resultado_simulacion_directa.value = f" ¡CADENA ACEPTADA DIRECTAMENTE! ('{cadena}')"
            txt_resultado_simulacion_directa.color = VERDE
        else:
            txt_resultado_simulacion_directa.value = f" CADENA RECHAZADA DIRECTAMENTE ('{cadena}')"
            txt_resultado_simulacion_directa.color = ROJO
        page.update()

    # =========================================================================
    # 2.2 ELIMINACIÓN DE TRANSICIONES λ
    # =========================================================================
    def ejecutar_eliminacion_lambda(e):
        nonlocal automata_sin_lambda_convertido
        data_table_afn_sin_lambda.rows = []
        data_table_pasos_eliminacion.rows = []
        panel_22_res.limpiar()

        if not automata_actual.estados:
            avisar_sin_automata(txt_info_conversion_lambda)
            return

        try:
            automata_sin_lambda_convertido, reporte = EliminadorLambda.eliminar_transiciones_lambda(
                automata_actual
            )
            nuevo = automata_sin_lambda_convertido

            txt_info_conversion_lambda.value = (
                ":) Conversión completada exitosamente:\n"
                f"• Q = {formatear_conjunto(nuevo.estados)}\n"
                f"• Σ = {formatear_conjunto(nuevo.alfabeto)}\n"
                f"• q0 = {nuevo.estado_inicial}\n"
                f"• F' = {formatear_conjunto(obtener_finales(nuevo))}"
            )
            txt_info_conversion_lambda.color = VERDE

            lineas = ["=== PASO 1: CERRADURAS LAMBDA CL(q) ==="]
            for q, cl in sorted(reporte["cerraduras_individuales"].items(), key=lambda kv: clave_estado(kv[0])):
                lineas.append(f"  • CL({q}) = {formatear_conjunto(cl)}")

            lineas.append("\n=== PASO 2: DETERMINACIÓN DE ESTADOS FINALES (F') ===")
            lineas.append(f"  Estados finales originales F = {formatear_conjunto(reporte['finales_originales'])}")
            for item in reporte["estados_finales_calculo"]:
                q = item["estado"]
                inter = formatear_conjunto(item["interseccion_F"]) if item["interseccion_F"] else "∅"
                veredicto = ":) Pertenece a F'" if item["es_final"] else ":( No pertenece a F'"
                lineas.append(f"  • CL({q}) = {formatear_conjunto(item['cl_q'])} ∩ F = {inter}  --->  {veredicto}")

            lineas.append("\n=== PASO 3: CÁLCULO DE LA FUNCIÓN DE TRANSICIÓN δ'(q, a) ===")
            lineas.append("  Fórmula: δ'(q, a) = CL( δ( CL(q), a ) )")
            txt_explicacion_paso_a_paso_22.value = "\n".join(lineas)

            data_table_pasos_eliminacion.rows = [
                ft.DataRow(
                    cells=[
                        ft.DataCell(ft.Text(item["estado"])),
                        ft.DataCell(ft.Text(item["simbolo"])),
                        ft.DataCell(ft.Text(formatear_conjunto(item["cl_origen"]))),
                        ft.DataCell(ft.Text(formatear_conjunto(item["alcanzables_directos"]) if item["alcanzables_directos"] else "∅")),
                        ft.DataCell(ft.Text(formatear_conjunto(item["resultado_cl"]) if item["resultado_cl"] else "∅")),
                    ]
                )
                for item in reporte.get("transiciones_desglose", [])
            ]

            llenar_tabla_transiciones(data_table_afn_sin_lambda, nuevo)

            panel_22_orig.mostrar(automata_actual)
            panel_22_res.mostrar(nuevo)
            btn_descargar_afn_sin_lambda.disabled = False
        except Exception as err:
            txt_info_conversion_lambda.value = f":( Error durante la conversión: {err}"
            txt_info_conversion_lambda.color = ROJO
        page.update()

    # =========================================================================
    # 2.3 AFN → AFD
    # =========================================================================
    def ejecutar_conversion_afd(e):
        nonlocal afd_convertido
        data_table_afd.rows = []
        panel_23_res.limpiar()

        if not automata_actual.estados:
            avisar_sin_automata(txt_info_afd)
            return

        try:
            afd_convertido, _ = ConvertidorSubconjuntos.afn_a_afd(automata_actual)

            txt_info_afd.value = (
                ":) Conversión a AFD completada exitosamente:\n"
                f"• Q' = {formatear_conjunto(afd_convertido.estados)}\n"
                f"• Σ = {formatear_conjunto(afd_convertido.alfabeto)}\n"
                f"• q0' = {afd_convertido.estado_inicial}\n"
                f"• F' = {formatear_conjunto(obtener_finales(afd_convertido))}"
            )
            txt_info_afd.color = VERDE

            mapeo = getattr(afd_convertido, "mapeo_subconjuntos", {})
            lineas = [f"{alias} = {formatear_conjunto(conj)}" for alias, conj in sorted(mapeo.items())]
            txt_mapeo_subconjuntos.value = "Equivalencia de subconjuntos:\n" + "\n".join(lineas)

            llenar_tabla_transiciones(data_table_afd, afd_convertido, titulo_col="Estado AFD")

            panel_23_orig.mostrar(automata_actual)
            panel_23_res.mostrar(afd_convertido)
            btn_descargar_afd_subconjuntos.disabled = False
        except Exception as err:
            txt_info_afd.value = f":( Error durante la conversión a AFD: {err}"
            txt_info_afd.color = ROJO
        page.update()

    # =========================================================================
    # 2.4 MINIMIZACIÓN
    # =========================================================================
    def ejecutar_minimizacion_afd(e):
        nonlocal afd_minimo_convertido
        data_table_afd_minimo.rows = []
        panel_24_res.limpiar()

        base = afd_convertido if (afd_convertido and afd_convertido.estados) else automata_actual
        if not base.estados:
            txt_info_minimizacion.value = "Primero carga un autómata o conviértelo a AFD."
            txt_info_minimizacion.color = AMBAR
            page.update()
            return

        try:
            afd_minimo_convertido, reporte = MinimizadorAFD.minimizar(base)

            txt_info_minimizacion.value = (
                ":) Minimización completada exitosamente:\n"
                f"• Q_min = {formatear_conjunto(afd_minimo_convertido.estados)}\n"
                f"• Σ = {formatear_conjunto(afd_minimo_convertido.alfabeto)}\n"
                f"• q0_min = {afd_minimo_convertido.estado_inicial}\n"
                f"• F_min = {formatear_conjunto(obtener_finales(afd_minimo_convertido))}"
            )
            txt_info_minimizacion.color = VERDE

            lineas = ["Paso 1: Partición Inicial", "  " + ",   ".join(reporte["p1_inicial"]), f"  {reporte['p1_nombre']}\n"]

            ultima_particion = reporte["p1_nombre"]
            for ronda in reporte["rondas"]:
                p_nombre = ronda["particion_nombre"]
                ultima_particion = p_nombre
                lineas.append(f"Paso 2, ronda {ronda['ronda_num']} (con {p_nombre})")

                for t_info in ronda["tablas_clases"]:
                    c_name = t_info["clase_analizada"]
                    if t_info.get("tiene_un_solo_estado"):
                        lineas.append(f"  {c_name} tiene un solo estado.")
                    else:
                        lineas.append(f"  La tabla de {c_name} es:")
                        lineas.append(f"    State | Transición | Clase en {p_nombre}")
                        for f in t_info["filas"]:
                            t_str = " ".join(f"{k}:{v}" for k, v in f["trans_estados"].items())
                            c_str = " ".join(f"{k}:{v}" for k, v in f["trans_clases"].items())
                            lineas.append(f"    {f['estado']:5} | {t_str:10} | {c_str}")
                    lineas.append(f"  {t_info['mensaje']}\n")

            lineas.append(
                f"Paso 4: Autómata Simplificado ({reporte['particion_final_nombre']} = {ultima_particion} y terminamos)"
            )
            txt_particiones_historial.value = "\n".join(lineas)

            definicion = reporte["definicion_clases"]
            llenar_tabla_transiciones(
                data_table_afd_minimo,
                afd_minimo_convertido,
                titulo_col="Clase",
                etiqueta_estado=lambda est: f" = {formatear_conjunto(definicion[est])}",
            )

            panel_24_orig.mostrar(base)
            panel_24_res.mostrar(afd_minimo_convertido)
            btn_descargar_afd_minimo.disabled = False
        except Exception as err:
            txt_info_minimizacion.value = f":( Error durante la minimización: {err}"
            txt_info_minimizacion.color = ROJO
        page.update()

    # =========================================================================
    # P4 · ER → AFN-λ (THOMPSON)
    # =========================================================================
    def ejecutar_construccion_thompson(e):
        nonlocal afn_thompson_generado
        patron = (input_regex.value or "").strip()

        if not patron:
            txt_status_regex.value = " Ingresa una expresión regular."
            txt_status_regex.color = AMBAR
            page.update()
            return

        try:
            ast, _patron_formateado = RegexParser.parse(patron)
            afn_thompson_generado, historial = ConstructorThompson().construir(ast)
            afn = afn_thompson_generado
            btn_descargar_jff.disabled = False
            txt_status_regex.value = (
                f":) Expresión VÁLIDA: '{patron}'\n"
                f"• Estados creados: {len(afn.estados)}\n"
                f"• Alfabeto Σ: {formatear_conjunto(afn.alfabeto)}\n"
                f"• Estado Inicial: {afn.estado_inicial}\n"
                f"• Estado Final: {formatear_conjunto(afn.estados_aceptacion)}"
            )
            txt_status_regex.color = VERDE

            lineas = ["=== CONSTRUCCIÓN DE THOMPSON PASO A PASO ==="]
            for i, paso in enumerate(historial, 1):
                lineas.append(f"Paso {i}: {paso['operacion']}")
                lineas.append(f"  • sub-inicial: {paso['estado_inicial']} | sub-final: {paso['estado_final']}")
            txt_pasos_thompson.value = "\n".join(lineas)

            llenar_tabla_transiciones(data_table_thompson, afn, simbolos_extra=("λ",))
            panel_thompson.mostrar(afn)
            btn_cargar_en_p3.disabled = False

        except RegexSyntaxError as err:
            marcador = " " * err.posicion + "^"
            txt_status_regex.value = (
                f":( ERROR SINTÁCTICO en la posición {err.posicion}:\n"
                f"  {patron}\n"
                f"  {marcador}\n"
                f"Mensaje: {err.mensaje}"
            )
            txt_status_regex.color = ROJO
            txt_pasos_thompson.value = ""
            data_table_thompson.rows = []
            panel_thompson.limpiar()
            btn_cargar_en_p3.disabled = True
        except Exception as err:
            txt_status_regex.value = f":( Error inesperado: {err}"
            txt_status_regex.color = ROJO
            btn_cargar_en_p3.disabled = True
        page.update()

    def enviar_afn_thompson_a_p3(e):
        nonlocal automata_actual
        if not afn_thompson_generado:
            return
        automata_actual = afn_thompson_generado
        page.automata_resultado = afn_thompson_generado
        limpiar_resultados()
        actualizar_vistas_definicion()
        txt_status_carga.value = ":) AFN-λ de Thompson cargado exitosamente en el sistema general."
        txt_status_carga.color = VERDE
        ir_a("editor")

    btn_cargar_en_p3.on_click = enviar_afn_thompson_a_p3

    # =========================================================================
    # P4 · AUTÓMATA → ER
    # =========================================================================
    def ejecutar_conversion_a_regex(e):
        if not automata_actual.estados:
            avisar_sin_automata(txt_status_ej3)
            return

        try:
            resultado = EliminadorEstados.convertir_a_er(automata_actual)
            regex_final = resultado["expresion_regular"]
            historial = resultado["pasos"]

            txt_status_ej3.value = " Conversión a Expresión Regular completada con éxito."
            txt_status_ej3.color = VERDE
            txt_resultado_regex_final.value = f"Éxito! Expresión Regular resultante:\n R = {regex_final}"
            txt_resultado_regex_final.color = VERDE

            lineas = ["=== HISTORIAL DE ELIMINACIÓN DE ESTADOS ==="]
            for idx, h in enumerate(historial, 1):
                lineas.append(f"\nPaso {idx}: {h['accion']}")
                lineas.append(f"  {h['descripcion']}")

            txt_historial_eliminacion.value = "\n".join(lineas)

        except Exception as err:
            txt_status_ej3.value = f" Error durante la conversión: {err}"
            txt_status_ej3.color = ROJO

        page.update()

    # =========================================================================
    # OPERACIONES AVANZADAS
    # =========================================================================
    def ejecutar_operacion_prefijos(e):
        nonlocal resultado_op1_actual
        cadena = (input_cadena_ops.value or "").strip()

        if not cadena:
            txt_status_ops.value = " Ingresa una cadena válida."
            txt_status_ops.color = AMBAR
            page.update()
            return

        try:
            res = OperacionesAvanzadas.calcular_prefijos_sufijos_subcadenas(cadena)
            res["cadena"] = cadena
            resultado_op1_actual = res

            txt_status_ops.value = f":) Análisis completado para '{cadena}' (n = {res['longitud_n']})"
            txt_status_ops.color = VERDE

            col_resultado_ops.controls = [
                ft.ResponsiveRow(
                    [
                        ft.Container(
                            nota("Una cadena de longitud n tiene exactamente (n + 1) prefijos (incluyendo λ)."),
                            col={"xs": 12, "lg": 6},
                        ),
                        ft.Container(
                            nota("Una cadena de longitud n tiene como máximo (n(n+1)/2 + 1) subcadenas distintas (incluyendo λ)."),
                            col={"xs": 12, "lg": 6},
                        ),
                    ],
                    spacing=12,
                    run_spacing=12,
                ),
                ft.ResponsiveRow(
                    [
                        bloque_fichas("Prefijos", res["prefijos"], ACENTO, res["total_prefijos"], col={"xs": 12, "lg": 6}),
                        bloque_fichas("Sufijos", res["sufijos"], MORADO, res["total_sufijos"], col={"xs": 12, "lg": 6}),
                        bloque_fichas("Subcadenas", res["subcadenas"], VERDE, res["total_subcadenas"], col=12),
                    ],
                    spacing=16,
                    run_spacing=16,
                ),
            ]
        except Exception as err:
            txt_status_ops.value = f":( Error: {err}"
            txt_status_ops.color = ROJO
        page.update()

    def guardar_informe_operaciones(e):
        if not resultado_op1_actual:
            txt_status_ops.value = " No hay resultados de subcadenas para exportar."
            txt_status_ops.color = AMBAR
            page.update()
            return

        try:
            ruta_informe = os.path.join(UPLOAD_DIR, "informe_subcadenas_prefijos.txt")
            contenido = OperacionesAvanzadas.generar_reporte_operaciones(resultado_op1_actual)
            with open(ruta_informe, "w", encoding="utf-8") as f:
                f.write(contenido)

            txt_status_ops.value = f":) Informe guardado en: {ruta_informe}"
            txt_status_ops.color = VERDE
        except Exception as err:
            txt_status_ops.value = f":( Error al guardar archivo: {err}"
            txt_status_ops.color = ROJO
        page.update()

    def ejecutar_cerradura(es_positiva: bool):
        alfabeto = input_alfabeto_cerradura.value or "a, b"
        try:
            n = int(input_longitud_max.value) if input_longitud_max.value else 3
            res = OperacionesAvanzadas.generar_cerraduras(alfabeto, n, es_positiva)

            col_resultado_cerradura.controls = [
                ft.Row(
                    [
                        ficha(f"{res['tipo']}", MORADO),
                        ficha(f"Σ = {res['alfabeto']}", ACENTO),
                        ficha(f"hasta n = {res['longitud_max']}", AMBAR),
                        ficha(f"{res['total']} cadenas generadas", VERDE),
                    ],
                    wrap=True,
                    spacing=8,
                    run_spacing=8,
                ),
                bloque_fichas("Elementos", res["cadenas"], VERDE, res["total"]),
            ]
        except ValueError as err:
            col_resultado_cerradura.controls = [ft.Text(f":( {err}", color=ROJO)]
        except Exception as err:
            col_resultado_cerradura.controls = [ft.Text(f":( Error inesperado: {err}", color=ROJO)]
        page.update()

    # =========================================================================
    # EJERCICIO 2 · AUTÓMATAS DE PILA (2.1 Definición y 2.2 Simulación gráfica)
    # =========================================================================
    txt_status_pda_def = ft.Text("", size=13, weight=ft.FontWeight.BOLD)
    txt_definicion_formal_pda = ft.Text("", size=13, selectable=True, font_family="Consolas")

    dropdown_ejemplo_pda = ft.Dropdown(
        label="Cargar ejemplo precargado",
        width=310,
        value="anbn_final",
        options=[ft.dropdown.Option(key=k, text=v[0]) for k, v in EJEMPLOS_PDA.items()],
        border_radius=10,
        border_color=BORDE,
        focused_border_color=ACENTO,
        filled=True,
        bgcolor=TARJETA_2,
        text_size=13,
    )

    input_pda_simbolo_pila = campo("Símbolo inicial de pila (Z₀)", width=210, value="Z")
    dropdown_pda_criterio = ft.Dropdown(
        label="Criterio de aceptación",
        width=260,
        value="estado_final",
        options=[
            ft.dropdown.Option("estado_final", "Por estado final (F)"),
            ft.dropdown.Option("pila_vacia", "Por pila vacía"),
            ft.dropdown.Option("ambos", "Estado final y pila vacía"),
        ],
        border_radius=10,
        border_color=BORDE,
        focused_border_color=ACENTO,
        filled=True,
        bgcolor=TARJETA_2,
        text_size=13,
    )

    input_pda_estado = campo("Nombre del estado (ej. q3)", width=200)
    chk_pda_inicial = ft.Checkbox(label="Estado inicial", value=False)
    chk_pda_final = ft.Checkbox(label="Estado final", value=False)
    row_chips_estados_pda = ft.Row(wrap=True, spacing=8, run_spacing=8)

    input_pda_t_origen = campo("Origen (ej. q0)", width=130)
    input_pda_t_entrada = campo("Lectura (vacío=λ)", width=150)
    input_pda_t_desapila = campo("Desapila (vacío=λ)", width=155)
    input_pda_t_destino = campo("Destino (ej. q1)", width=130)
    input_pda_t_apila = campo("Apila (vacío=λ)", width=155)

    tabla_transiciones_pda = estilo_tabla(
        ft.DataTable(
            columns=[
                ft.DataColumn(ft.Text("Origen")),
                ft.DataColumn(ft.Text("Lectura")),
                ft.DataColumn(ft.Text("Desapila")),
                ft.DataColumn(ft.Text("Destino")),
                ft.DataColumn(ft.Text("Apila")),
                ft.DataColumn(ft.Text("Etiqueta")),
                ft.DataColumn(ft.Text("Acción")),
            ],
            rows=[],
        )
    )

    def _limpiar_sim_pda():
        nonlocal resultado_sim_pda, indice_recorrido_pda, indice_paso_pda
        resultado_sim_pda = None
        indice_recorrido_pda = 0
        indice_paso_pda = 0
        txt_resultado_sim_pda.value = ""
        txt_info_paso_pda.value = ""
        dropdown_recorrido_pda.options = []
        dropdown_recorrido_pda.value = None
        dropdown_recorrido_pda.visible = False
        btn_pda_anterior.disabled = True
        btn_pda_siguiente.disabled = True
        btn_pda_reiniciar.disabled = True
        row_estado_pda_inspect.controls.clear()
        col_visual_pila.controls.clear()
        tabla_configs_pda.rows = []
        panel_pda_sim.resaltar()

    def actualizar_vista_pda_definicion(forzar_layout=False):
        input_pda_simbolo_pila.value = pda_actual.simbolo_inicial_pila
        dropdown_pda_criterio.value = pda_actual.criterio_aceptacion

        criterio_legible = {
            "estado_final": "Estado final (F)",
            "pila_vacia": "Pila vacía",
            "ambos": "Estado final y pila vacía",
        }.get(pda_actual.criterio_aceptacion, pda_actual.criterio_aceptacion)

        txt_definicion_formal_pda.value = (
            "Definición Formal del Autómata de Pila M = (Q, Σ, Γ, δ, q₀, Z₀, F):\n"
            f"• Q  = {formatear_conjunto(pda_actual.estados) if pda_actual.estados else '∅'}\n"
            f"• Σ  = {formatear_conjunto(pda_actual.alfabeto_entrada) if pda_actual.alfabeto_entrada else '∅'}\n"
            f"• Γ  = {formatear_conjunto(pda_actual.alfabeto_pila) if pda_actual.alfabeto_pila else '∅'}\n"
            f"• q₀ = {pda_actual.estado_inicial or '∅'}\n"
            f"• Z₀ = {pda_actual.simbolo_inicial_pila or 'λ'}\n"
            f"• F  = {formatear_conjunto(pda_actual.estados_aceptacion) if pda_actual.estados_aceptacion else '∅'}\n"
            f"• Criterio de aceptación = {criterio_legible}"
        )

        # Chips interactivos de estados
        chips = []
        for est in sorted(pda_actual.estados, key=clave_estado):
            es_ini = est == pda_actual.estado_inicial
            es_fin = est in pda_actual.estados_aceptacion
            etiqueta = f"{'→ ' if es_ini else ''}{'* ' if es_fin else ''}{est}"
            color = VERDE if es_fin else (ACENTO if es_ini else TEXTO)
            chips.append(
                ft.Container(
                    content=ft.Row(
                        [
                            ft.Text(etiqueta, size=13, color=color, font_family="Consolas"),
                            ft.IconButton(
                                icon=ft.icons.CLOSE,
                                icon_size=14,
                                icon_color=ROJO,
                                tooltip=f"Eliminar estado {est}",
                                on_click=lambda _, s=est: eliminar_estado_pda_click(s),
                            ),
                        ],
                        spacing=2,
                        tight=True,
                    ),
                    padding=ft.padding.only(left=10, right=2, top=2, bottom=2),
                    border_radius=8,
                    bgcolor=mezclar(color, TARJETA, 0.14),
                    border=ft.border.all(1, mezclar(color, TARJETA, 0.35)),
                )
            )
        row_chips_estados_pda.controls = chips

        # Tabla de transiciones δ
        filas = []
        for idx, t in enumerate(pda_actual.lista_transiciones):
            filas.append(
                ft.DataRow(
                    cells=[
                        ft.DataCell(ft.Text(t.origen, weight=ft.FontWeight.BOLD)),
                        ft.DataCell(ft.Text(t.entrada or "λ", color=MORADO if not t.entrada else TEXTO)),
                        ft.DataCell(ft.Text(t.desapila or "λ")),
                        ft.DataCell(ft.Text(t.destino, weight=ft.FontWeight.BOLD)),
                        ft.DataCell(ft.Text(t.apila or "λ")),
                        ft.DataCell(ft.Text(t.etiqueta(), font_family="Consolas", color=ACENTO)),
                        ft.DataCell(
                            ft.IconButton(
                                icon=ft.icons.DELETE_OUTLINE,
                                icon_size=18,
                                icon_color=ROJO,
                                tooltip="Eliminar transición",
                                on_click=lambda _, i=idx: eliminar_transicion_pda_click(i),
                            )
                        ),
                    ]
                )
            )
        tabla_transiciones_pda.rows = filas

        panel_pda_def.mostrar(pda_actual, forzar_layout=forzar_layout)
        panel_pda_sim.mostrar(pda_actual, forzar_layout=forzar_layout)

    def cargar_ejemplo_pda_click(_=None):
        nonlocal pda_actual
        clave = dropdown_ejemplo_pda.value or "anbn_final"
        nombre, factory = EJEMPLOS_PDA[clave]
        pda_actual = factory()
        _limpiar_sim_pda()
        actualizar_vista_pda_definicion(forzar_layout=True)
        txt_status_pda_def.value = f":) Ejemplo cargado: {nombre}"
        txt_status_pda_def.color = VERDE
        page.update()

    def limpiar_pda_click(_=None):
        nonlocal pda_actual
        pda_actual = AutomataPila(
            simbolo_inicial_pila=(input_pda_simbolo_pila.value or "Z").strip() or "Z",
            criterio_aceptacion=dropdown_pda_criterio.value or "estado_final",
        )
        _limpiar_sim_pda()
        actualizar_vista_pda_definicion(forzar_layout=True)
        txt_status_pda_def.value = "Lienzo de AP limpio. Agrega estados y transiciones."
        txt_status_pda_def.color = ACENTO
        page.update()

    def aplicar_config_general_pda(_=None):
        simb = (input_pda_simbolo_pila.value or "").strip()
        pda_actual.simbolo_inicial_pila = simb if simb not in SIMBOLOS_LAMBDA else ""
        pda_actual.criterio_aceptacion = dropdown_pda_criterio.value or "estado_final"
        pda_actual.recalcular_alfabetos()
        _limpiar_sim_pda()
        actualizar_vista_pda_definicion()
        txt_status_pda_def.value = ":) Parámetros generales del AP actualizados."
        txt_status_pda_def.color = VERDE
        page.update()

    def agregar_estado_pda_click(_=None):
        nombre = (input_pda_estado.value or "").strip()
        if not nombre:
            txt_status_pda_def.value = " Escribe un nombre para el estado."
            txt_status_pda_def.color = AMBAR
            page.update()
            return
        try:
            es_fin = bool(chk_pda_final.value)
            if not es_fin:
                pda_actual.estados_aceptacion.discard(nombre)
            pda_actual.agregar_estado(
                nombre, es_inicial=bool(chk_pda_inicial.value), es_final=es_fin
            )
            input_pda_estado.value = ""
            _limpiar_sim_pda()
            actualizar_vista_pda_definicion()
            txt_status_pda_def.value = f":) Estado '{nombre}' actualizado."
            txt_status_pda_def.color = VERDE
        except Exception as err:
            txt_status_pda_def.value = f":( {err}"
            txt_status_pda_def.color = ROJO
        page.update()

    def eliminar_estado_pda_click(nombre_estado):
        pda_actual.eliminar_estado(nombre_estado)
        _limpiar_sim_pda()
        actualizar_vista_pda_definicion()
        txt_status_pda_def.value = f"Estado '{nombre_estado}' eliminado."
        txt_status_pda_def.color = TENUE
        page.update()

    def agregar_transicion_pda_click(_=None):
        try:
            t = pda_actual.agregar_transicion(
                origen=input_pda_t_origen.value or "",
                entrada=input_pda_t_entrada.value or "",
                desapila=input_pda_t_desapila.value or "",
                destino=input_pda_t_destino.value or "",
                apila=input_pda_t_apila.value or "",
            )
            input_pda_t_entrada.value = ""
            input_pda_t_desapila.value = ""
            input_pda_t_apila.value = ""
            _limpiar_sim_pda()
            actualizar_vista_pda_definicion()
            txt_status_pda_def.value = f":) Transición agregada: {t}"
            txt_status_pda_def.color = VERDE
        except Exception as err:
            txt_status_pda_def.value = f":( {err}"
            txt_status_pda_def.color = ROJO
        page.update()

    def eliminar_transicion_pda_click(indice):
        pda_actual.eliminar_transicion(indice)
        _limpiar_sim_pda()
        actualizar_vista_pda_definicion()
        txt_status_pda_def.value = "Transición eliminada."
        txt_status_pda_def.color = TENUE
        page.update()

    # --- Controles y lógica de 2.2 Simulación gráfica de AP -------------------
    input_cadena_pda = campo("Cadena de entrada para AP (vacío = λ)", width=310)
    txt_resultado_sim_pda = ft.Text("", size=16, weight=ft.FontWeight.BOLD)
    txt_info_paso_pda = ft.Text("", size=13, color=TENUE, font_family="Consolas")

    dropdown_recorrido_pda = ft.Dropdown(
        label="Recorrido / Rama de ejecución",
        width=360,
        options=[],
        visible=False,
        border_radius=10,
        border_color=BORDE,
        focused_border_color=ACENTO,
        filled=True,
        bgcolor=TARJETA_2,
        text_size=13,
    )

    btn_pda_anterior = boton_secundario("Anterior", ft.icons.SKIP_PREVIOUS, disabled=True)
    btn_pda_siguiente = boton_primario("Siguiente", ft.icons.SKIP_NEXT, disabled=True)
    btn_pda_reiniciar = boton_secundario("Reiniciar", ft.icons.REPLAY, disabled=True)

    row_estado_pda_inspect = ft.Row(wrap=True, spacing=12, run_spacing=12)
    col_visual_pila = ft.Column(spacing=6, horizontal_alignment=ft.CrossAxisAlignment.CENTER)

    tabla_configs_pda = estilo_tabla(
        ft.DataTable(
            columns=[
                ft.DataColumn(ft.Text("ID")),
                ft.DataColumn(ft.Text("Estado")),
                ft.DataColumn(ft.Text("Entrada pendiente")),
                ft.DataColumn(ft.Text("Tope")),
                ft.DataColumn(ft.Text("Pila (tope → fondo)")),
                ft.DataColumn(ft.Text("Transición aplicada")),
                ft.DataColumn(ft.Text("Estatus")),
            ],
            rows=[],
        )
    )

    def _renderizar_pila_visual(pila_tupla):
        col_visual_pila.controls.clear()
        col_visual_pila.controls.append(
            ft.Text("TOPE DE PILA", size=11, weight=ft.FontWeight.BOLD, color=AMBAR)
        )
        if not pila_tupla:
            col_visual_pila.controls.append(
                ft.Container(
                    content=ft.Text("∅ (Pila vacía)", size=13, color=TENUE, font_family="Consolas"),
                    width=190,
                    padding=ft.padding.symmetric(vertical=12, horizontal=10),
                    alignment=ft.alignment.center,
                    border_radius=8,
                    bgcolor=TARJETA_2,
                    border=ft.border.all(1, BORDE),
                )
            )
            return

        for idx, simbolo in enumerate(pila_tupla):
            es_tope = idx == 0
            color_celda = AMBAR if es_tope else ACENTO
            col_visual_pila.controls.append(
                ft.Container(
                    content=ft.Row(
                        [
                            ft.Text(
                                str(simbolo),
                                size=14,
                                weight=ft.FontWeight.BOLD,
                                color=TEXTO,
                                font_family="Consolas",
                            ),
                            ft.Text(
                                "← tope" if es_tope else "",
                                size=11,
                                color=AMBAR,
                            ),
                        ],
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    ),
                    width=190,
                    padding=ft.padding.symmetric(vertical=8, horizontal=14),
                    border_radius=8,
                    bgcolor=mezclar(color_celda, TARJETA, 0.25 if es_tope else 0.12),
                    border=ft.border.all(2 if es_tope else 1, color_celda),
                )
            )

    def _seleccionar_recorrido_por_config(id_config_objetivo):
        nonlocal indice_recorrido_pda, indice_paso_pda
        if not resultado_sim_pda:
            return
        for r_idx, camino in enumerate(resultado_sim_pda.recorridos):
            for p_idx, cfg in enumerate(camino):
                if cfg.id_config == id_config_objetivo:
                    indice_recorrido_pda = r_idx
                    indice_paso_pda = p_idx
                    dropdown_recorrido_pda.value = str(r_idx)
                    actualizar_vista_paso_pda()
                    return

    def actualizar_vista_paso_pda():
        if not resultado_sim_pda:
            return
        recorridos = resultado_sim_pda.recorridos
        camino = recorridos[indice_recorrido_pda]
        total_pasos = len(camino) - 1
        cfg = camino[indice_paso_pda]
        es_ultimo = indice_paso_pda == total_pasos

        btn_pda_anterior.disabled = indice_paso_pda <= 0
        btn_pda_siguiente.disabled = indice_paso_pda >= total_pasos
        btn_pda_reiniciar.disabled = False

        txt_info_paso_pda.value = (
            f"Recorrido {indice_recorrido_pda + 1}/{len(recorridos)}  |  "
            f"Transición {indice_paso_pda} de {total_pasos}  |  "
            f"Configuraciones totales exploradas: {resultado_sim_pda.total_configuraciones}"
        )

        # Tarjetas de inspección: Estado, Transición, Entrada pendiente, Tope
        trans_txt = str(cfg.transicion) if cfg.transicion else "Inicio (sin transición previa)"
        ent_pend_txt = cfg.entrada_pendiente if cfg.entrada_pendiente != "" else "λ (toda leída)"

        row_estado_pda_inspect.controls = [
            ficha(f"Estado actual: {cfg.estado}", ACENTO),
            ficha(f"Entrada pendiente: {ent_pend_txt}", VERDE if cfg.entrada_pendiente == "" else AMBAR),
            ficha(f"Tope de pila: {cfg.tope}", AMBAR),
            ficha(f"Pila completa: {cfg.pila_texto}", MORADO),
            ficha(f"Paso: {trans_txt}", TEXTO),
        ]

        _renderizar_pila_visual(cfg.pila)

        # Tabla de configuraciones concurrentes en el mismo nivel de transición (no determinismo)
        configs_nivel = resultado_sim_pda.configuraciones_por_paso.get(cfg.paso, [cfg])
        filas_cfg = []
        for c in configs_nivel:
            es_esta = c.id_config == cfg.id_config
            estatus = "ACEPTADA" if c.es_aceptada else ("Activa aquí" if es_esta else "Rama paralela")
            color_est = VERDE if c.es_aceptada else (AMBAR if es_esta else TENUE)
            filas_cfg.append(
                ft.DataRow(
                    selected=es_esta,
                    on_select_changed=lambda _, cid=c.id_config: _seleccionar_recorrido_por_config(cid),
                    cells=[
                        ft.DataCell(ft.Text(f"#{c.id_config}", font_family="Consolas")),
                        ft.DataCell(ft.Text(c.estado, weight=ft.FontWeight.BOLD)),
                        ft.DataCell(ft.Text(c.entrada_pendiente or "λ", font_family="Consolas")),
                        ft.DataCell(ft.Text(c.tope, font_family="Consolas", color=AMBAR)),
                        ft.DataCell(ft.Text(c.pila_texto, font_family="Consolas")),
                        ft.DataCell(ft.Text(c.transicion.etiqueta() if c.transicion else "Inicio")),
                        ft.DataCell(ft.Text(estatus, color=color_est, weight=ft.FontWeight.BOLD)),
                    ],
                )
            )
        tabla_configs_pda.rows = filas_cfg

        aristas = {cfg.arista_activa} if cfg.arista_activa else set()
        panel_pda_sim.resaltar(
            estados_activos={cfg.estado},
            aristas_activas=aristas,
            color=VERDE if cfg.es_aceptada else AMBAR,
            es_final_aceptado=es_ultimo and cfg.es_aceptada,
        )
        page.update()

    def ejecutar_simulacion_pda(_=None):
        nonlocal resultado_sim_pda, indice_recorrido_pda, indice_paso_pda
        cadena = (input_cadena_pda.value or "").strip()

        try:
            resultado_sim_pda = SimuladorPDA.simular(pda_actual, cadena)
            indice_recorrido_pda = 0
            indice_paso_pda = 0

            if panel_pda_sim.objeto is not pda_actual:
                panel_pda_sim.mostrar(pda_actual)

            if resultado_sim_pda.aceptada:
                txt_resultado_sim_pda.value = (
                    f"¡CADENA ACEPTADA! ('{cadena or 'λ'}') — Criterio cumplido en al menos un recorrido."
                )
                txt_resultado_sim_pda.color = VERDE
            else:
                txt_resultado_sim_pda.value = (
                    f"CADENA RECHAZADA ('{cadena or 'λ'}') — Ningún recorrido consumió toda la cadena cumpliendo el criterio."
                )
                txt_resultado_sim_pda.color = ROJO

            opciones_rec = []
            for idx, rec in enumerate(resultado_sim_pda.recorridos):
                ultimo = rec[-1]
                tag = "ACEPTADA" if ultimo.es_aceptada else "Rechazada"
                opciones_rec.append(
                    ft.dropdown.Option(
                        key=str(idx),
                        text=f"Recorrido {idx + 1} ({tag} • {len(rec) - 1} transiciones)",
                    )
                )
            dropdown_recorrido_pda.options = opciones_rec
            dropdown_recorrido_pda.value = "0"
            dropdown_recorrido_pda.visible = len(opciones_rec) > 1

            actualizar_vista_paso_pda()
        except Exception as err:
            txt_resultado_sim_pda.value = f":( Error al simular AP: {err}"
            txt_resultado_sim_pda.color = ROJO
            page.update()

    def al_cambiar_recorrido_pda(e):
        nonlocal indice_recorrido_pda, indice_paso_pda
        if not resultado_sim_pda or dropdown_recorrido_pda.value is None:
            return
        indice_recorrido_pda = int(dropdown_recorrido_pda.value)
        indice_paso_pda = 0
        actualizar_vista_paso_pda()

    dropdown_recorrido_pda.on_change = al_cambiar_recorrido_pda

    def pda_paso_anterior_click(_):
        nonlocal indice_paso_pda
        if indice_paso_pda > 0:
            indice_paso_pda -= 1
            actualizar_vista_paso_pda()

    def pda_paso_siguiente_click(_):
        nonlocal indice_paso_pda
        if resultado_sim_pda:
            camino = resultado_sim_pda.recorridos[indice_recorrido_pda]
            if indice_paso_pda < len(camino) - 1:
                indice_paso_pda += 1
                actualizar_vista_paso_pda()

    def pda_paso_reiniciar_click(_):
        nonlocal indice_paso_pda
        if resultado_sim_pda:
            indice_paso_pda = 0
            actualizar_vista_paso_pda()

    btn_pda_anterior.on_click = pda_paso_anterior_click
    btn_pda_siguiente.on_click = pda_paso_siguiente_click
    btn_pda_reiniciar.on_click = pda_paso_reiniciar_click
    # =========================================================================
    # PRÁCTICA 7 · GRAMÁTICA INDEPENDIENTE DEL CONTEXTO → AP (2.1)
    # =========================================================================
    dropdown_ejemplo_gic = ft.Dropdown(
        label="Ejemplos de GIC",
        width=290,
        value="anbn",
        options=[ft.dropdown.Option(key=k, text=v[0]) for k, v in EJEMPLOS_GIC.items()],
        border_radius=10,
        border_color=BORDE,
        focused_border_color=ACENTO,
        filled=True,
        bgcolor=TARJETA_2,
        text_size=13,
    )

    input_gic_simbolo_inicial = campo(
        "Variable inicial S (opcional)",
        width=210,
        value="S",
        hint_text="Por defecto: 1ra variable",
    )

    dropdown_gic_modo_pda = ft.Dropdown(
        label="Criterio de aceptación del AP",
        width=310,
        value="pila_vacia",
        options=[
            ft.dropdown.Option("pila_vacia", "Por pila vacía (1 estado, estándar)"),
            ft.dropdown.Option("estado_final", "Por estado final (3 estados)"),
        ],
        border_radius=10,
        border_color=BORDE,
        focused_border_color=ACENTO,
        filled=True,
        bgcolor=TARJETA_2,
        text_size=13,
    )

    input_gic_producciones = ft.TextField(
        label="Producciones de la gramática (una variable a la izquierda, ej. S -> aSb | ab)",
        value="S -> aSb | ab",
        multiline=True,
        min_lines=5,
        max_lines=10,
        text_size=14,
        filled=True,
        bgcolor=TARJETA_2,
        border_radius=10,
        border_color=BORDE,
        focused_border_color=ACENTO,
        label_style=ft.TextStyle(color=TENUE),
        text_style=ft.TextStyle(font_family="Consolas", color=TEXTO),
    )

    txt_status_gic = ft.Text("", size=14, weight=ft.FontWeight.BOLD)
    txt_resumen_formal_gic = ft.Text(
        "Introduce una gramática y presiona 'Convertir GIC a AP'.",
        size=13,
        selectable=True,
        font_family="Consolas",
    )
    txt_criterio_gic_pda = ft.Text(
        "Aquí se mostrará el criterio de aceptación del autómata de pila equivalente.",
        size=13,
        selectable=True,
        color=TEXTO,
    )

    tabla_corresp_producciones = estilo_tabla(
        ft.DataTable(
            columns=[
                ft.DataColumn(ft.Text("#")),
                ft.DataColumn(ft.Text("Producción (A → α)")),
                ft.DataColumn(ft.Text("Transición λ equivalente")),
                ft.DataColumn(ft.Text("Etiqueta en diagrama")),
                ft.DataColumn(ft.Text("Operación sobre la pila")),
            ],
            rows=[],
        )
    )

    tabla_transiciones_lectura_gic = estilo_tabla(
        ft.DataTable(
            columns=[
                ft.DataColumn(ft.Text("Terminal (a ∈ T)")),
                ft.DataColumn(ft.Text("Transición de lectura")),
                ft.DataColumn(ft.Text("Etiqueta en diagrama")),
                ft.DataColumn(ft.Text("Acción")),
            ],
            rows=[],
        )
    )

    btn_cargar_gic_en_simulador = boton_primario(
        "Simular AP en el simulador gráfico",
        ft.icons.PLAY_FOR_WORK,
        disabled=True,
    )

    def cargar_ejemplo_gic_click(_=None):
        clave = dropdown_ejemplo_gic.value or "anbn"
        nombre, simb_ini, reglas = EJEMPLOS_GIC[clave]
        input_gic_simbolo_inicial.value = simb_ini
        input_gic_producciones.value = reglas
        txt_status_gic.value = f"Plantilla cargada: {nombre}. Presiona 'Convertir GIC a AP'."
        txt_status_gic.color = ACENTO
        page.update()

    def ejecutar_conversion_gic_a_pda(_=None):
        nonlocal resultado_gic_actual
        tabla_corresp_producciones.rows = []
        tabla_transiciones_lectura_gic.rows = []
        panel_gic_pda.limpiar()
        btn_cargar_gic_en_simulador.disabled = True

        try:
            gramatica = GramaticaIndependienteContexto.desde_texto(
                texto=input_gic_producciones.value or "",
                simbolo_inicial_forzado=input_gic_simbolo_inicial.value or "",
            )
            modo = dropdown_gic_modo_pda.value or "pila_vacia"
            res = ConversorGICaPDA.convertir(gramatica, modo_aceptacion=modo)
            resultado_gic_actual = res
            pda = res.pda

            txt_status_gic.value = (
                f":) Conversión completada: {len(gramatica.producciones)} producciones → "
                f"{len(pda.lista_transiciones)} transiciones en el AP equivalente."
            )
            txt_status_gic.color = VERDE

            lines_formal = [
                "=== GRAMÁTICA INDEPENDIENTE DEL CONTEXTO G = (V, T, P, S) ===",
                f"• V = {formatear_conjunto(gramatica.variables)}",
                f"• T = {formatear_conjunto(gramatica.terminales) if gramatica.terminales else '∅'}",
                f"• S = {gramatica.simbolo_inicial}",
                f"• |P| = {len(gramatica.producciones)} producciones",
                "",
                "=== AUTÓMATA DE PILA EQUIVALENTE M = (Q, Σ, Γ, δ, q₀, Z₀, F) ===",
                f"• Q  = {formatear_conjunto(pda.estados)}",
                f"• Σ  = {formatear_conjunto(pda.alfabeto_entrada) if pda.alfabeto_entrada else '∅'}",
                f"• Γ  = {formatear_conjunto(pda.alfabeto_pila)}",
                f"• q₀ = {pda.estado_inicial}",
                f"• Z₀ = {pda.simbolo_inicial_pila}",
                f"• F  = {formatear_conjunto(pda.estados_aceptacion) if pda.estados_aceptacion else '∅'}",
            ]
            txt_resumen_formal_gic.value = "\n".join(lines_formal)

            txt_criterio_gic_pda.value = f"{res.criterio_titulo}\n{res.criterio_detalle}"
            txt_criterio_gic_pda.color = VERDE

            filas_prod = []
            for idx, item in enumerate(res.correspondencia_producciones, start=1):
                filas_prod.append(
                    ft.DataRow(
                        cells=[
                            ft.DataCell(ft.Text(str(idx), color=TENUE)),
                            ft.DataCell(
                                ft.Text(
                                    str(item.produccion),
                                    weight=ft.FontWeight.BOLD,
                                    color=ACENTO,
                                    font_family="Consolas",
                                )
                            ),
                            ft.DataCell(
                                ft.Text(
                                    str(item.transicion),
                                    color=MORADO,
                                    font_family="Consolas",
                                )
                            ),
                            ft.DataCell(
                                ft.Text(
                                    item.transicion.etiqueta(),
                                    font_family="Consolas",
                                    weight=ft.FontWeight.BOLD,
                                )
                            ),
                            ft.DataCell(ft.Text(item.explicacion, size=12, color=TENUE)),
                        ]
                    )
                )
            tabla_corresp_producciones.rows = filas_prod

            filas_lect = []
            for item in res.transiciones_lectura:
                filas_lect.append(
                    ft.DataRow(
                        cells=[
                            ft.DataCell(
                                ft.Text(
                                    item.terminal,
                                    weight=ft.FontWeight.BOLD,
                                    color=VERDE,
                                    font_family="Consolas",
                                )
                            ),
                            ft.DataCell(ft.Text(str(item.transicion), font_family="Consolas")),
                            ft.DataCell(
                                ft.Text(
                                    item.transicion.etiqueta(),
                                    font_family="Consolas",
                                    color=ACENTO,
                                )
                            ),
                            ft.DataCell(ft.Text(item.explicacion, size=12, color=TENUE)),
                        ]
                    )
                )
            tabla_transiciones_lectura_gic.rows = filas_lect

            panel_gic_pda.mostrar(pda, forzar_layout=True)
            btn_cargar_gic_en_simulador.disabled = False

        except Exception as err:
            resultado_gic_actual = None
            txt_status_gic.value = f":( Error en la gramática: {err}"
            txt_status_gic.color = ROJO
            txt_criterio_gic_pda.value = "Corrige la gramática para generar el criterio y el AP."
            txt_criterio_gic_pda.color = TENUE

        page.update()

    def enviar_pda_de_gic_a_simulador(_=None):
        nonlocal pda_actual
        if not resultado_gic_actual:
            return
        pda_actual = resultado_gic_actual.pda
        _limpiar_sim_pda()
        actualizar_vista_pda_definicion(forzar_layout=True)
        txt_status_pda_def.value = (
            ":) AP generado desde la Gramática Independiente del Contexto cargado en el simulador."
        )
        txt_status_pda_def.color = VERDE
        ir_a("pila_sim")

    btn_cargar_gic_en_simulador.on_click = enviar_pda_de_gic_a_simulador

    # =========================================================================
    # PRÁCTICA 8 · MÁQUINA DE TURING — 2.1 DEFINICIÓN DE LA MÁQUINA
    # =========================================================================
    txt_status_mt_def = ft.Text("", size=14, weight=ft.FontWeight.BOLD)
    txt_definicion_formal_mt = ft.Text("", size=13, selectable=True, font_family="Consolas")

    dropdown_ejemplo_mt = ft.Dropdown(
        label="Ejemplos precargados de MT",
        width=280,
        value="anbn",
        options=[ft.dropdown.Option(key=k, text=v[0]) for k, v in EJEMPLOS_MT.items()],
        border_radius=10,
        border_color=BORDE,
        focused_border_color=ACENTO,
        filled=True,
        bgcolor=TARJETA_2,
        text_size=13,
    )

    input_mt_estados = campo("Estados Q (separados por coma)", width=300, value="q0, q1, q2, q3, q4")
    input_mt_sigma = campo("Alfabeto de entrada Σ (sin blanco)", width=250, value="a, b")
    input_mt_gamma = campo("Alfabeto de cinta Γ", width=270, value="a, b, X, Y, □")
    input_mt_blanco = campo("Símbolo blanco (B)", width=160, value="□")
    input_mt_inicial = campo("Estado inicial (q₀)", width=170, value="q0")
    input_mt_finales = campo("Estados de aceptación F (coma)", width=250, value="q4")

    input_mt_transicion_texto = campo(
        "Transición: estado_actual, símbolo_cinta > estado_siguiente, símbolo_escribir, dirección (L o R)",
        width=620,
        hint_text="Ejemplo: q0, a > q1, X, R",
    )

    tabla_transiciones_mt = estilo_tabla(
        ft.DataTable(
            columns=[
                ft.DataColumn(ft.Text("Estado actual")),
                ft.DataColumn(ft.Text("Lee (cinta)")),
                ft.DataColumn(ft.Text("Estado siguiente")),
                ft.DataColumn(ft.Text("Escribe")),
                ft.DataColumn(ft.Text("Dirección")),
                ft.DataColumn(ft.Text("Formato completo")),
                ft.DataColumn(ft.Text("Acción")),
            ],
            rows=[],
        )
    )

    def _parsear_lista_coma(texto: str) -> list[str]:
        return [item.strip() for item in (texto or "").split(",") if item.strip()]

    def actualizar_vista_mt_definicion(forzar_layout=False):
        input_mt_estados.value = ", ".join(sorted(mt_actual.estados, key=clave_estado))
        input_mt_sigma.value = ", ".join(sorted(mt_actual.alfabeto_entrada))
        input_mt_gamma.value = ", ".join(sorted(mt_actual.alfabeto_cinta))
        input_mt_blanco.value = mt_actual.simbolo_blanco
        input_mt_inicial.value = mt_actual.estado_inicial
        input_mt_finales.value = ", ".join(sorted(mt_actual.estados_aceptacion, key=clave_estado))

        txt_definicion_formal_mt.value = mt_actual.resumen_formal()

        filas = []
        for idx, t in enumerate(mt_actual.lista_transiciones):
            filas.append(
                ft.DataRow(
                    cells=[
                        ft.DataCell(ft.Text(t.estado_actual, weight=ft.FontWeight.BOLD)),
                        ft.DataCell(ft.Text(t.simbolo_cinta, font_family="Consolas", color=AMBAR)),
                        ft.DataCell(ft.Text(t.estado_siguiente, weight=ft.FontWeight.BOLD)),
                        ft.DataCell(ft.Text(t.simbolo_escribir, font_family="Consolas", color=VERDE)),
                        ft.DataCell(ft.Text(t.direccion_movimiento, weight=ft.FontWeight.BOLD, color=MORADO)),
                        ft.DataCell(ft.Text(str(t), font_family="Consolas", color=ACENTO)),
                        ft.DataCell(
                            ft.IconButton(
                                icon=ft.icons.DELETE_OUTLINE,
                                icon_size=18,
                                icon_color=ROJO,
                                tooltip="Eliminar transición",
                                on_click=lambda _, i=idx: eliminar_transicion_mt_click(i),
                            )
                        ),
                    ]
                )
            )
        tabla_transiciones_mt.rows = filas
        panel_mt_def.mostrar(mt_actual, forzar_layout=forzar_layout)

    def cargar_ejemplo_mt_click(_=None):
        nonlocal mt_actual
        clave = dropdown_ejemplo_mt.value or "anbn"
        nombre, factory = EJEMPLOS_MT[clave]
        mt_actual = factory()
        _limpiar_sim_mt()
        actualizar_vista_mt_definicion(forzar_layout=True)
        txt_status_mt_def.value = f":) Ejemplo cargado: {nombre}"
        txt_status_mt_def.color = VERDE
        page.update()

    def limpiar_mt_click(_=None):
        nonlocal mt_actual
        mt_actual = MaquinaTuring()
        _limpiar_sim_mt()
        input_mt_estados.value = "q0, q1"
        input_mt_sigma.value = "a, b"
        input_mt_gamma.value = "a, b, □"
        input_mt_blanco.value = "□"
        input_mt_inicial.value = "q0"
        input_mt_finales.value = "q1"
        tabla_transiciones_mt.rows = []
        txt_definicion_formal_mt.value = "Define los conjuntos arriba y presiona 'Guardar definición'."
        panel_mt_def.limpiar()
        txt_status_mt_def.value = "Lienzo de Máquina de Turing limpio."
        txt_status_mt_def.color = ACENTO
        page.update()

    def guardar_definicion_mt_click(_=None):
        try:
            mt_actual.configurar_conjuntos(
                estados=_parsear_lista_coma(input_mt_estados.value),
                alfabeto_entrada=_parsear_lista_coma(input_mt_sigma.value),
                alfabeto_cinta=_parsear_lista_coma(input_mt_gamma.value),
                simbolo_blanco=(input_mt_blanco.value or "□").strip(),
                estado_inicial=(input_mt_inicial.value or "").strip(),
                estados_aceptacion=_parsear_lista_coma(input_mt_finales.value),
            )
            _limpiar_sim_mt()
            actualizar_vista_mt_definicion()
            txt_status_mt_def.value = ":) Definición formal de la Máquina de Turing validada y guardada."
            txt_status_mt_def.color = VERDE
        except Exception as err:
            txt_status_mt_def.value = f":( Error de validación: {err}"
            txt_status_mt_def.color = ROJO
        page.update()

    def agregar_transicion_mt_click(_=None):
        try:
            nueva = mt_actual.agregar_transicion_desde_texto(input_mt_transicion_texto.value or "")
            _limpiar_sim_mt()
            input_mt_transicion_texto.value = ""
            actualizar_vista_mt_definicion()
            txt_status_mt_def.value = f":) Transición agregada: {nueva}"
            txt_status_mt_def.color = VERDE
        except Exception as err:
            txt_status_mt_def.value = f":( {err}"
            txt_status_mt_def.color = ROJO
        page.update()

    def eliminar_transicion_mt_click(indice: int):
        mt_actual.eliminar_transicion(indice)
        _limpiar_sim_mt()
        actualizar_vista_mt_definicion()
        txt_status_mt_def.value = "Transición eliminada."
        txt_status_mt_def.color = TENUE
        page.update()
    # --- Controles y lógica de 2.2 Simulación gráfica de Máquina de Turing ---
    input_cadena_mt = campo("Cadena de entrada para MT (vacío = blanco)", width=310, value="aabb")
    input_limite_pasos_mt = campo("Límite máximo de pasos", width=190, value="200")

    txt_info_paso_mt = ft.Text("", size=13, color=TENUE, font_family="Consolas")
    txt_resultado_sim_mt = ft.Text("", size=16, weight=ft.FontWeight.BOLD)
    row_operacion_mt_inspect = ft.Row(wrap=True, spacing=10, run_spacing=10)
    row_cinta_visual_mt = ft.Row(wrap=False, spacing=4, scroll=ft.ScrollMode.AUTO)

    btn_mt_anterior = boton_secundario("Anterior", ft.icons.SKIP_PREVIOUS, disabled=True)
    btn_mt_siguiente = boton_primario("Siguiente", ft.icons.SKIP_NEXT, disabled=True)
    btn_mt_corrido = boton_primario("Ejecutar de corrido", ft.icons.FAST_FORWARD, disabled=True)
    btn_mt_reiniciar = boton_secundario("Reiniciar", ft.icons.REPLAY, disabled=True)

    tabla_di_mt = estilo_tabla(
        ft.DataTable(
            columns=[
                ft.DataColumn(ft.Text("Paso")),
                ft.DataColumn(ft.Text("Estado")),
                ft.DataColumn(ft.Text("Descripción Instantánea (u [q] v)")),
                ft.DataColumn(ft.Text("Transición / Operación realizada")),
            ],
            rows=[],
        )
    )

    def _limpiar_sim_mt():
        nonlocal resultado_sim_mt, indice_paso_mt
        resultado_sim_mt = None
        indice_paso_mt = 0
        txt_info_paso_mt.value = ""
        txt_resultado_sim_mt.value = ""
        row_operacion_mt_inspect.controls.clear()
        row_cinta_visual_mt.controls.clear()
        tabla_di_mt.rows = []
        btn_mt_anterior.disabled = True
        btn_mt_siguiente.disabled = True
        btn_mt_corrido.disabled = True
        btn_mt_reiniciar.disabled = True
        panel_mt_sim.resaltar()

    def _renderizar_cinta_mt(paso_obj):
        celdas = []
        inicio = paso_obj.indice_inicio_cinta
        pos_cab = paso_obj.posicion_cabezal

        celdas.append(
            ft.Container(
                content=ft.Text("… □", size=14, color=TENUE, font_family="Consolas"),
                padding=ft.padding.symmetric(horizontal=10, vertical=16),
            )
        )

        for offset, simbolo in enumerate(paso_obj.cinta):
            idx_real = inicio + offset
            es_cabezal = idx_real == pos_cab
            borde_col = AMBAR if es_cabezal else BORDE
            fondo_col = mezclar(AMBAR, TARJETA, 0.25) if es_cabezal else TARJETA_2

            celdas.append(
                ft.Container(
                    content=ft.Column(
                        [
                            ft.Text(
                                "▼ CABEZA" if es_cabezal else f"[{idx_real}]",
                                size=10,
                                weight=ft.FontWeight.BOLD if es_cabezal else ft.FontWeight.NORMAL,
                                color=AMBAR if es_cabezal else TENUE,
                                font_family="Consolas",
                            ),
                            ft.Text(
                                simbolo,
                                size=18,
                                weight=ft.FontWeight.BOLD,
                                color=TEXTO,
                                font_family="Consolas",
                            ),
                        ],
                        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                        spacing=4,
                    ),
                    width=64,
                    padding=ft.padding.symmetric(vertical=8, horizontal=4),
                    border_radius=10,
                    bgcolor=fondo_col,
                    border=ft.border.all(2.5 if es_cabezal else 1, borde_col),
                )
            )

        celdas.append(
            ft.Container(
                content=ft.Text("□ …", size=14, color=TENUE, font_family="Consolas"),
                padding=ft.padding.symmetric(horizontal=10, vertical=16),
            )
        )
        row_cinta_visual_mt.controls = celdas

    def _seleccionar_paso_mt(nuevo_idx: int):
        nonlocal indice_paso_mt
        if not resultado_sim_mt:
            return
        if 0 <= nuevo_idx < len(resultado_sim_mt.pasos):
            indice_paso_mt = nuevo_idx
            actualizar_vista_paso_mt()

    def actualizar_vista_paso_mt():
        if not resultado_sim_mt:
            return

        total_pasos = len(resultado_sim_mt.pasos) - 1
        paso = resultado_sim_mt.pasos[indice_paso_mt]
        es_ultimo = indice_paso_mt == total_pasos

        btn_mt_anterior.disabled = indice_paso_mt <= 0
        btn_mt_siguiente.disabled = indice_paso_mt >= total_pasos
        btn_mt_corrido.disabled = indice_paso_mt >= total_pasos
        btn_mt_reiniciar.disabled = False

        txt_info_paso_mt.value = (
            f"Paso {indice_paso_mt} de {total_pasos}  |  "
            f"Estado: {paso.estado}  |  "
            f"Posición de cabeza: celda {paso.posicion_cabezal} (leyendo '{paso.simbolo_bajo_cabezal}')"
        )

        if es_ultimo:
            txt_resultado_sim_mt.value = resultado_sim_mt.mensaje_final
            if resultado_sim_mt.estado_resultado == "ACEPTADA":
                txt_resultado_sim_mt.color = VERDE
            elif resultado_sim_mt.estado_resultado == "INCONCLUSO":
                txt_resultado_sim_mt.color = AMBAR
            else:
                txt_resultado_sim_mt.color = ROJO
        else:
            txt_resultado_sim_mt.value = (
                f"Simulación en curso… ({indice_paso_mt}/{total_pasos} pasos ejecutados)"
            )
            txt_resultado_sim_mt.color = AMBAR

        if paso.transicion_aplicada is not None:
            t = paso.transicion_aplicada
            row_operacion_mt_inspect.controls = [
                ficha(f"Estado actual: {paso.estado}", ACENTO),
                ficha(f"Transición: {t}", MORADO),
                ficha(f"Escribió: '{t.simbolo_escribir}'", VERDE),
                ficha(f"Movimiento: {t.direccion_movimiento}", AMBAR),
                ficha(f"DI: {paso.descripcion_instantanea}", TEXTO),
            ]
        else:
            row_operacion_mt_inspect.controls = [
                ficha(f"Estado inicial: {paso.estado}", ACENTO),
                ficha(f"Leyendo: '{paso.simbolo_bajo_cabezal}'", AMBAR),
                ficha(f"DI: {paso.descripcion_instantanea}", TEXTO),
            ]

        _renderizar_cinta_mt(paso)

        filas_di = []
        for p in resultado_sim_mt.pasos:
            es_este = p.paso == indice_paso_mt
            filas_di.append(
                ft.DataRow(
                    selected=es_este,
                    on_select_changed=lambda _, idx=p.paso: _seleccionar_paso_mt(idx),
                    cells=[
                        ft.DataCell(
                            ft.Text(
                                f"{'▶ ' if es_este else ''}{p.paso}",
                                weight=ft.FontWeight.BOLD if es_este else ft.FontWeight.NORMAL,
                                color=AMBAR if es_este else TENUE,
                            )
                        ),
                        ft.DataCell(ft.Text(p.estado, weight=ft.FontWeight.BOLD)),
                        ft.DataCell(
                            ft.Text(
                                p.descripcion_instantanea,
                                font_family="Consolas",
                                color=AMBAR if es_este else TEXTO,
                            )
                        ),
                        ft.DataCell(ft.Text(p.operacion_texto, size=12, color=TENUE)),
                    ],
                )
            )
        tabla_di_mt.rows = filas_di

        aristas = {paso.arista_activa} if paso.arista_activa else set()
        color_diagrama = (
            VERDE
            if (es_ultimo and resultado_sim_mt.estado_resultado == "ACEPTADA")
            else (ROJO if (es_ultimo and resultado_sim_mt.estado_resultado == "RECHAZADA") else AMBAR)
        )
        panel_mt_sim.resaltar(
            estados_activos={paso.estado},
            aristas_activas=aristas,
            color=color_diagrama,
            es_final_aceptado=es_ultimo and resultado_sim_mt.estado_resultado == "ACEPTADA",
        )
        page.update()

    def ejecutar_simulacion_mt(_=None):
        nonlocal resultado_sim_mt, indice_paso_mt
        try:
            limite = int((input_limite_pasos_mt.value or "200").strip())
            resultado_sim_mt = SimuladorMT.simular(
                mt=mt_actual,
                cadena=input_cadena_mt.value or "",
                limite_pasos=limite,
            )
            indice_paso_mt = 0
            if panel_mt_sim.objeto is not mt_actual:
                panel_mt_sim.mostrar(mt_actual)
            actualizar_vista_paso_mt()
        except Exception as err:
            _limpiar_sim_mt()
            txt_resultado_sim_mt.value = f":( Error al simular la Máquina de Turing: {err}"
            txt_resultado_sim_mt.color = ROJO
            page.update()

    def mt_paso_anterior_click(_):
        nonlocal indice_paso_mt
        if resultado_sim_mt and indice_paso_mt > 0:
            indice_paso_mt -= 1
            actualizar_vista_paso_mt()

    def mt_paso_siguiente_click(_):
        nonlocal indice_paso_mt
        if resultado_sim_mt and indice_paso_mt < len(resultado_sim_mt.pasos) - 1:
            indice_paso_mt += 1
            actualizar_vista_paso_mt()

    def mt_ejecutar_corrido_click(_):
        nonlocal indice_paso_mt
        if resultado_sim_mt:
            indice_paso_mt = len(resultado_sim_mt.pasos) - 1
            actualizar_vista_paso_mt()

    def mt_reiniciar_click(_):
        nonlocal indice_paso_mt
        if resultado_sim_mt:
            indice_paso_mt = 0
            actualizar_vista_paso_mt()

    btn_mt_anterior.on_click = mt_paso_anterior_click
    btn_mt_siguiente.on_click = mt_paso_siguiente_click
    btn_mt_corrido.on_click = mt_ejecutar_corrido_click
    btn_mt_reiniciar.on_click = mt_reiniciar_click
    # =========================================================================
    # VISTAS
    # =========================================================================

    def construir_vista(controles):
        return ft.Column(controles, spacing=18, scroll=ft.ScrollMode.AUTO, expand=True, visible=False)

    def fila_botones(*controles):
        return ft.Row(list(controles), spacing=12, wrap=True, run_spacing=12)

    def pareja(*tarjetas):
        return ft.ResponsiveRow(list(tarjetas), spacing=16, run_spacing=16)

    vistas = {
        # ---------------------------------------------------------------- Autómata
        "editor": construir_vista(
            [
                encabezado_vista(
                    "Autómata",
                    "Diagrama, definición formal y tabla de transiciones del autómata cargado.",
                ),
                panel_def.card,
                pareja(
                    tarjeta(
                        [txt_definicion_formal],
                        "Definición formal",
                        icono=ft.icons.FUNCTIONS,
                        col={"xs": 12, "lg": 4},
                    ),
                    tarjeta(
                        [con_scroll_horizontal(data_table_transiciones)],
                        "Tabla de transiciones (δ)",
                        icono=ft.icons.TABLE_CHART,
                        col={"xs": 12, "lg": 8},
                    ),
                ),
            ]
        ),
        # ---------------------------------------------------------------- Archivos
        "archivos": construir_vista(
            [
                encabezado_vista(
                    "Archivos",
                    "Importa autómatas (.jff, .json, .xml) o lotes de cadenas (.txt) y exporta el autómata actual.",
                ),
                pareja(
                    tarjeta(
                        [
                            ft.Text(
                                "Soporta autómatas (.jff, .json, .xml) y lotes de cadenas (.txt).",
                                size=13,
                                color=TENUE,
                            ),
                            fila_botones(
                                boton_primario(
                                    "Cargar autómata o lote .txt",
                                    ft.icons.UPLOAD_FILE,
                                    on_click=lambda _: abrir_dialogo_abrir(),
                                )
                            ),
                        ],
                        "Importar",
                        icono=ft.icons.UPLOAD_FILE,
                        col={"xs": 12, "lg": 6},
                    ),
                    tarjeta(
                        [
                            ft.Text(
                                "Guarda el autómata actual como .json, .jff o .xml.",
                                size=13,
                                color=TENUE,
                            ),
                            fila_botones(
                                boton_secundario(
                                    "Guardar autómata",
                                    ft.icons.SAVE,
                                    on_click=lambda _: abrir_dialogo_guardar(),
                                )
                            ),
                        ],
                        "Exportar",
                        icono=ft.icons.SAVE,
                        col={"xs": 12, "lg": 6},
                    ),
                ),
                tarjeta([txt_status_carga], "Estado"),
            ]
        ),
        # -------------------------------------------------------------- Simulación
        "simulacion": construir_vista(
            [
                encabezado_vista(
                    "Simulación paso a paso",
                    "Ingresa una cadena y avanza o retrocede símbolo por símbolo viendo estados y transiciones activas.",
                ),
                tarjeta(
                    [
                        fila_botones(
                            input_cadena_simular,
                            boton_primario("Iniciar", ft.icons.PLAY_ARROW, on_click=ejecutar_simulacion),
                            btn_paso_anterior,
                            btn_paso_siguiente,
                            btn_paso_reiniciar,
                        ),
                        row_progreso_cadena,
                        txt_info_paso_sim,
                        txt_resultado_simulacion,
                    ],
                    "Control de simulación",
                    icono=ft.icons.PLAY_ARROW,
                ),
                panel_sim.card,
                tarjeta(
                    [caja_codigo(list_pasos_simulacion)],
                    "Historial de rastreo (clausura-λ)",
                    icono=ft.icons.CHECKLIST,
                ),
            ]
        ),
        # ------------------------------------------------------- 2.1 Cerradura λ
        "cerradura": construir_vista(
            [
                encabezado_vista(
                    "Cerradura λ y simulación directa",
                    "Calcula la cerradura-λ de un estado y simula un AFN-λ sin convertirlo.",
                ),
                panel_cl.card,
                pareja(
                    tarjeta(
                        [
                            fila_botones(
                                dropdown_estado_cerradura,
                                boton_primario(
                                    "Calcular CL(s)",
                                    ft.icons.CALCULATE,
                                    on_click=calcular_cerradura_individual,
                                ),
                            ),
                            txt_resultado_cerradura,
                        ],
                        "Cerradura λ de un estado",
                        icono=ft.icons.CALCULATE,
                        col={"xs": 12, "lg": 5},
                    ),
                    tarjeta(
                        [
                            fila_botones(
                                input_cadena_directa,
                                boton_primario(
                                    "Simular AFN-λ",
                                    ft.icons.PLAY_ARROW,
                                    on_click=ejecutar_simulacion_directa,
                                ),
                            ),
                            txt_resultado_simulacion_directa,
                        ],
                        "Simulación directa de AFN-λ",
                        "Sin conversión previa",
                        icono=ft.icons.PLAY_ARROW,
                        col={"xs": 12, "lg": 7},
                    ),
                ),
                tarjeta(
                    [con_scroll_horizontal(data_table_pasos_directos)],
                    "Pasos de la simulación directa",
                    icono=ft.icons.TABLE_CHART,
                ),
            ]
        ),
        # ------------------------------------------------------- 2.2 AFN-λ → AFN
        "lambda": construir_vista(
            [
                encabezado_vista(
                    "AFN-λ a AFN",
                    "Elimina las transiciones λ y compara el autómata original con el resultado.",
                ),
                tarjeta(
                    [
                        fila_botones(
                            boton_primario(
                                "Convertir a AFN sin λ",
                                ft.icons.TRANSFORM,
                                on_click=ejecutar_eliminacion_lambda,
                            ),
                            btn_descargar_afn_sin_lambda,
                        ),
                        txt_info_conversion_lambda,
                    ],
                    "Conversión",
                    icono=ft.icons.CLEANING_SERVICES,
                ),
                pareja(panel_22_orig.card, panel_22_res.card),
                tarjeta(
                    [caja_codigo(txt_explicacion_paso_a_paso_22)],
                    "Procedimiento detallado",
                    icono=ft.icons.CHECKLIST,
                ),
                tarjeta(
                    [con_scroll_horizontal(data_table_pasos_eliminacion)],
                    "Desglose de transiciones",
                    "δ'(q, a) = CL(δ(CL(q), a))",
                    icono=ft.icons.TABLE_CHART,
                ),
                tarjeta(
                    [con_scroll_horizontal(data_table_afn_sin_lambda)],
                    "Tabla de transiciones resultante (δ')",
                    icono=ft.icons.TABLE_CHART,
                ),
            ]
        ),
        # ----------------------------------------------------------- 2.3 AFN → AFD
        "afd": construir_vista(
            [
                encabezado_vista(
                    "Conversion AFD",
                    "Construcción por subconjuntos: cada estado del AFD agrupa estados del AFN.",
                ),
                tarjeta(
                    [
                        fila_botones(
                            boton_primario(
                                "Convertir a AFD",
                                ft.icons.AUTO_FIX_HIGH,
                                on_click=ejecutar_conversion_afd,
                            ),
                            btn_descargar_afd_subconjuntos,
                        ),
                        txt_info_afd,
                    ],
                    "Conversión",
                    icono=ft.icons.MERGE_TYPE,
                ),
                pareja(panel_23_orig.card, panel_23_res.card),
                tarjeta(
                    [caja_codigo(txt_mapeo_subconjuntos)],
                    "Equivalencia de subconjuntos",
                    icono=ft.icons.CHECKLIST,
                ),
                tarjeta(
                    [con_scroll_horizontal(data_table_afd)],
                    "Tabla de transiciones del AFD resultante",
                    icono=ft.icons.TABLE_CHART,
                ),
            ]
        ),
        # -------------------------------------------------------- 2.4 Minimización
        "minimizar": construir_vista(
            [
                encabezado_vista(
                    "Minimizar AFD",
                    "Algoritmo de partición: une los estados equivalentes del AFD.",
                ),
                tarjeta(
                    [
                        fila_botones(
                            boton_primario(
                                "Minimizar AFD",
                                ft.icons.COMPRESS,
                                on_click=ejecutar_minimizacion_afd,
                            ),
                            btn_descargar_afd_minimo,
                        ),
                        txt_info_minimizacion,
                    ],
                    "Minimización",
                    icono=ft.icons.COMPRESS,
                ),
                pareja(panel_24_orig.card, panel_24_res.card),
                tarjeta(
                    [caja_codigo(txt_particiones_historial)],
                    "Historial de particiones",
                    icono=ft.icons.CHECKLIST,
                ),
                tarjeta(
                    [con_scroll_horizontal(data_table_afd_minimo)],
                    "Tabla de transiciones del AFD mínimo",
                    icono=ft.icons.TABLE_CHART,
                ),
            ]
        ),
        # ------------------------------------------------------ 2.5 Lote de cadenas
        "lote": construir_vista(
            [
                encabezado_vista(
                    "Validación en lote",
                    "Evalúa muchas cadenas de un archivo .txt contra el autómata cargado.",
                ),
                tarjeta(
                    [
                        fila_botones(
                            boton_primario(
                                "Cargar archivo .txt de cadenas",
                                ft.icons.UPLOAD_FILE,
                                on_click=lambda _: abrir_dialogo_lote(),
                            ),
                            btn_guardar_reporte_lote,
                        ),
                        txt_status_lote,
                    ],
                    "Archivo de cadenas",
                    icono=ft.icons.CHECKLIST,
                ),
                tarjeta(
                    [con_scroll_horizontal(data_table_lote)],
                    "Resultados de la evaluación masiva",
                    icono=ft.icons.TABLE_CHART,
                ),
            ]
        ),
        # ----------------------------------------------------------- P4 Thompson
        "thompson": construir_vista(
            [
                encabezado_vista(
                    "Expresión regular a AFN-λ",
                    "Construcción de Thompson. Operadores válidos: |, +, *, paréntesis y punto.",
                ),
                tarjeta(
                    [
                        fila_botones(
                            input_regex,
                            boton_primario(
                                "Construir AFN-λ",
                                ft.icons.AUTO_AWESOME,
                                on_click=ejecutar_construccion_thompson,
                            ),
                            btn_cargar_en_p3,
                            btn_descargar_jff,
                        ),
                        txt_status_regex,
                    ],
                    "Expresión regular",
                    icono=ft.icons.CODE,
                ),
                panel_thompson.card,
                tarjeta(
                    [caja_codigo(txt_pasos_thompson)],
                    "Construcción paso a paso",
                    icono=ft.icons.CHECKLIST,
                ),
                tarjeta(
                    [con_scroll_horizontal(data_table_thompson)],
                    "Tabla de transiciones del AFN-λ",
                    icono=ft.icons.TABLE_CHART,
                ),
            ]
        ),
        # ------------------------------------------------------ P4 Autómata → ER
        "a_regex": construir_vista(
            [
                encabezado_vista(
                    "Autómata a expresión regular",
                    "Importa un AFD, verifica su determinismo y obtén la expresión regular por eliminación de estados.",
                ),
                panel_er.card,
                tarjeta(
                    [
                        fila_botones(
                            boton_primario(
                                "Verificar y obtener ER",
                                ft.icons.AUTO_FIX_HIGH,
                                on_click=ejecutar_conversion_a_regex,
                            )
                        ),
                        txt_status_ej3,
                    ],
                    "Verificación",
                    icono=ft.icons.TRANSFORM,
                ),
                tarjeta([caja_codigo(txt_resultado_regex_final)], "Resultado", icono=ft.icons.CODE),
                tarjeta(
                    [caja_codigo(txt_historial_eliminacion)],
                    "Desglose del autómata generalizado",
                    icono=ft.icons.CHECKLIST,
                ),
            ]
        ),
        # ---------------------------------------------------- Operaciones avanzadas
        "operaciones": construir_vista(
            [
                encabezado_vista(
                    "Operaciones avanzadas",
                    "Prefijos, sufijos y subcadenas de una cadena, y cerraduras sobre un alfabeto.",
                ),
                tarjeta(
                    [
                        fila_botones(
                            input_cadena_ops,
                            boton_primario("Calcular", ft.icons.PLAY_ARROW, on_click=ejecutar_operacion_prefijos),
                            boton_secundario(
                                "Guardar reporte (.txt)",
                                ft.icons.SAVE,
                                on_click=guardar_informe_operaciones,
                            ),
                        ),
                        txt_status_ops,
                        col_resultado_ops,
                    ],
                    "Subcadenas, prefijos y sufijos",
                    icono=ft.icons.CALCULATE,
                ),
                tarjeta(
                    [
                        fila_botones(input_alfabeto_cerradura, input_longitud_max),
                        fila_botones(
                            boton_primario(
                                "Calcular Σ* (Kleene)",
                                ft.icons.ALL_INCLUSIVE,
                                on_click=lambda _: ejecutar_cerradura(False),
                            ),
                            boton_secundario(
                                "Calcular Σ⁺ (positiva)",
                                ft.icons.ADD_CIRCLE,
                                on_click=lambda _: ejecutar_cerradura(True),
                            ),
                        ),
                        col_resultado_cerradura,
                    ],
                    "Cerradura de Kleene (Σ*) y cerradura positiva (Σ⁺)",
                    icono=ft.icons.ALL_INCLUSIVE,
                ),
            ]
        ),
        # -------------------------------------------- AP 2.1 Definición y diagrama
        "pila_def": construir_vista(
            [
                encabezado_vista(
                    "Autómata de Pila — Definición y dibujo",
                    "Define estados, transiciones (lectura, desapila / apila), símbolo inicial de pila y criterio de aceptación.",
                ),
                tarjeta(
                    [
                        fila_botones(
                            dropdown_ejemplo_pda,
                            boton_primario(
                                "Cargar ejemplo",
                                ft.icons.AUTO_AWESOME,
                                on_click=cargar_ejemplo_pda_click,
                            ),
                            boton_secundario(
                                "Nuevo AP vacío",
                                ft.icons.CLEAR_ALL,
                                on_click=limpiar_pda_click,
                            ),
                            boton_primario(
                                "Ir a simulación gráfica",
                                ft.icons.PLAY_ARROW,
                                on_click=lambda _: ir_a("pila_sim"),
                            ),
                        ),
                        fila_botones(
                            input_pda_simbolo_pila,
                            dropdown_pda_criterio,
                            boton_secundario(
                                "Aplicar configuración",
                                ft.icons.CHECK,
                                on_click=aplicar_config_general_pda,
                            ),
                        ),
                        txt_status_pda_def,
                    ],
                    "Configuración general y plantillas",
                    icono=ft.icons.TUNE,
                ),
                panel_pda_def.card,
                pareja(
                    tarjeta(
                        [
                            fila_botones(
                                input_pda_estado,
                                chk_pda_inicial,
                                chk_pda_final,
                                boton_primario(
                                    "Guardar estado",
                                    ft.icons.ADD_CIRCLE_OUTLINE,
                                    on_click=agregar_estado_pda_click,
                                ),
                            ),
                            row_chips_estados_pda,
                            caja_codigo(txt_definicion_formal_pda),
                        ],
                        "Estados y definición formal",
                        icono=ft.icons.ACCOUNT_TREE,
                        col={"xs": 12, "lg": 5},
                    ),
                    tarjeta(
                        [
                            fila_botones(
                                input_pda_t_origen,
                                input_pda_t_entrada,
                                input_pda_t_desapila,
                                input_pda_t_destino,
                                input_pda_t_apila,
                                boton_primario(
                                    "Agregar transición",
                                    ft.icons.ADD,
                                    on_click=agregar_transicion_pda_click,
                                ),
                            ),
                            con_scroll_horizontal(tabla_transiciones_pda),
                        ],
                        "Transiciones δ(q, a, X) → (p, γ)",
                        "Deja Lectura, Desapila o Apila vacíos para representar λ",
                        icono=ft.icons.TABLE_CHART,
                        col={"xs": 12, "lg": 7},
                    ),
                ),
            ]
        ),
        # --------------------------------------------- AP 2.2 Simulación gráfica
        "pila_sim": construir_vista(
            [
                encabezado_vista(
                    "Autómata de Pila — Simulación gráfica",
                    "Avanza o retrocede transición por transición visualizando el estado activo, la pila y las configuraciones paralelas.",
                ),
                tarjeta(
                    [
                        fila_botones(
                            input_cadena_pda,
                            boton_primario(
                                "Simular cadena",
                                ft.icons.PLAY_ARROW,
                                on_click=ejecutar_simulacion_pda,
                            ),
                            btn_pda_anterior,
                            btn_pda_siguiente,
                            btn_pda_reiniciar,
                            dropdown_recorrido_pda,
                        ),
                        txt_info_paso_pda,
                        txt_resultado_sim_pda,
                        row_estado_pda_inspect,
                    ],
                    "Control de simulación paso a paso",
                    icono=ft.icons.PLAY_ARROW,
                ),
                pareja(
                    ft.Container(panel_pda_sim.card, col={"xs": 12, "lg": 9}),
                    tarjeta(
                        [
                            ft.Container(
                                content=col_visual_pila,
                                alignment=ft.alignment.center,
                                padding=10,
                            )
                        ],
                        "Pila actual",
                        "Tope → Fondo",
                        icono=ft.icons.LAYERS,
                        col={"xs": 12, "lg": 3},
                    ),
                ),
                tarjeta(
                    [con_scroll_horizontal(tabla_configs_pda)],
                    "Configuraciones en este paso (ramificaciones no deterministas)",
                    "Haz clic en una fila para cambiar el diagrama al recorrido de esa configuración",
                    icono=ft.icons.CALL_SPLIT,
                ),
            ]
        ),
        # ----------------------------------- P7 · 2.1 Definición y conversión GIC → AP
        "gic_pda": construir_vista(
            [
                encabezado_vista(
                    "Gramática Independiente del Contexto → Autómata de Pila (2.1)",
                    "Introduce una GIC con una sola variable a la izquierda por producción, obtén su AP equivalente y revisa la correspondencia de transiciones.",
                ),
                tarjeta(
                    [
                        nota(
                            "Escribe una producción por línea (o separadas por ';'). Usa '->' o '→' y '|' para alternativas. "
                            "Cada producción debe tener una sola variable en el lado izquierdo (ej. S -> aSb | ab | λ)."
                        ),
                        fila_botones(
                            dropdown_ejemplo_gic,
                            boton_secundario(
                                "Cargar ejemplo",
                                ft.icons.DOWNLOAD_DONE,
                                on_click=cargar_ejemplo_gic_click,
                            ),
                            input_gic_simbolo_inicial,
                            dropdown_gic_modo_pda,
                        ),
                        input_gic_producciones,
                        fila_botones(
                            boton_primario(
                                "Convertir GIC a AP",
                                ft.icons.TRANSFORM,
                                on_click=ejecutar_conversion_gic_a_pda,
                            ),
                            btn_cargar_gic_en_simulador,
                        ),
                        txt_status_gic,
                    ],
                    "Definición de la Gramática Independiente del Contexto (G)",
                    icono=ft.icons.EDIT_NOTE,
                ),
                pareja(
                    tarjeta(
                        [caja_codigo(txt_resumen_formal_gic)],
                        "Definición formal (G y AP equivalente)",
                        icono=ft.icons.FUNCTIONS,
                        col={"xs": 12, "lg": 7},
                    ),
                    tarjeta(
                        [
                            nota(
                                "La conversión estándar transforma las derivaciones más a la izquierda de G en transiciones sobre la pila de M."
                            ),
                            caja_codigo(txt_criterio_gic_pda),
                        ],
                        "Criterio de aceptación del AP",
                        icono=ft.icons.VERIFIED,
                        col={"xs": 12, "lg": 5},
                    ),
                ),
                tarjeta(
                    [
                        ft.Text(
                            "Por cada producción A → α ∈ P se crea una transición λ que reemplaza la variable A en el tope de la pila por α.",
                            size=12,
                            color=TENUE,
                        ),
                        con_scroll_horizontal(tabla_corresp_producciones),
                    ],
                    "Correspondencia: Producción ↔ Transición λ",
                    icono=ft.icons.SWAP_HORIZ,
                ),
                tarjeta(
                    [
                        ft.Text(
                            "Por cada símbolo terminal a ∈ T se crea una transición de lectura que consume 'a' de la entrada y lo desapila.",
                            size=12,
                            color=TENUE,
                        ),
                        con_scroll_horizontal(tabla_transiciones_lectura_gic),
                    ],
                    "Transiciones de lectura (terminales)",
                    icono=ft.icons.INPUT,
                ),
                panel_gic_pda.card,
            ]
        ),
        # ---------------------------------------- P8 · 2.1 Definición Máquina de Turing
        "mt_def": construir_vista(
            [
                encabezado_vista(
                    "Máquina de Turing (1 cinta) — 2.1 Definición de la máquina",
                    "Define los conjuntos formales M = (Q, Σ, Γ, δ, q₀, B, F), captura transiciones deterministas o importa archivos .jff de JFLAP.",
                ),
                tarjeta(
                    [
                        fila_botones(
                            dropdown_ejemplo_mt,
                            boton_secundario(
                                "Cargar ejemplo",
                                ft.icons.AUTO_AWESOME,
                                on_click=cargar_ejemplo_mt_click,
                            ),
                            boton_primario(
                                "Importar desde JFLAP (.jff)",
                                ft.icons.UPLOAD_FILE,
                                on_click=abrir_dialogo_mt_jff,
                            ),
                            boton_secundario(
                                "Nueva MT vacía",
                                ft.icons.CLEAR_ALL,
                                on_click=limpiar_mt_click,
                            ),
                        ),
                        nota(
                            "Restricciones verificadas: el símbolo blanco (B) no puede pertenecer al alfabeto de entrada Σ, "
                            "todo símbolo de transición debe pertenecer a Γ, la dirección solo puede ser L o R, y no se permiten transiciones duplicadas para (estado, símbolo)."
                        ),
                        fila_botones(
                            input_mt_estados,
                            input_mt_sigma,
                            input_mt_gamma,
                        ),
                        fila_botones(
                            input_mt_blanco,
                            input_mt_inicial,
                            input_mt_finales,
                            boton_primario(
                                "Guardar definición",
                                ft.icons.CHECK_CIRCLE_OUTLINE,
                                on_click=guardar_definicion_mt_click,
                            ),
                        ),
                        txt_status_mt_def,
                    ],
                    "Conjuntos formales e importación .jff",
                    icono=ft.icons.TUNE,
                ),
                pareja(
                    tarjeta(
                        [caja_codigo(txt_definicion_formal_mt)],
                        "Tupla formal M = (Q, Σ, Γ, δ, q₀, B, F)",
                        icono=ft.icons.FUNCTIONS,
                        col={"xs": 12, "lg": 5},
                    ),
                    ft.Container(panel_mt_def.card, col={"xs": 12, "lg": 7}),
                ),
                tarjeta(
                    [
                        fila_botones(
                            input_mt_transicion_texto,
                            boton_primario(
                                "Agregar transición",
                                ft.icons.ADD,
                                on_click=agregar_transicion_mt_click,
                            ),
                        ),
                        con_scroll_horizontal(tabla_transiciones_mt),
                    ],
                    "Captura de transiciones δ(q, X) = (p, Y, D)",
                    "Formato obligatorio: estado_actual, símbolo_cinta > estado_siguiente, símbolo_escribir, dirección (L o R)",
                    icono=ft.icons.TABLE_CHART,
                ),
            ]
        ),
        # ----------------------------------------- P8 · 2.2 Simulación gráfica MT
        "mt_sim": construir_vista(
            [
                encabezado_vista(
                    "Máquina de Turing — 2.2 Simulación gráfica",
                    "Avanza o retrocede paso a paso o ejecuta de corrido observando la cinta infinita, la cabeza lectora, el diagrama resaltado y las descripciones instantáneas.",
                ),
                tarjeta(
                    [
                        fila_botones(
                            input_cadena_mt,
                            input_limite_pasos_mt,
                            boton_primario(
                                "Simular cadena",
                                ft.icons.PLAY_ARROW,
                                on_click=ejecutar_simulacion_mt,
                            ),
                            btn_mt_anterior,
                            btn_mt_siguiente,
                            btn_mt_corrido,
                            btn_mt_reiniciar,
                        ),
                        txt_info_paso_mt,
                        txt_resultado_sim_mt,
                        row_operacion_mt_inspect,
                    ],
                    "Control de ejecución y límite de parada",
                    icono=ft.icons.PLAY_ARROW,
                ),
                tarjeta(
                    [row_cinta_visual_mt],
                    "Cinta de lectura / escritura (expansión dinámica hacia ambos lados)",
                    "La celda marcada indica la posición actual de la cabeza",
                    icono=ft.icons.LINEAR_SCALE,
                ),
                panel_mt_sim.card,
                tarjeta(
                    [con_scroll_horizontal(tabla_di_mt)],
                    "Sucesión de Descripciones Instantáneas (DI)",
                    "Haz clic en cualquier fila para saltar directamente a ese paso",
                    icono=ft.icons.FORMAT_LIST_NUMBERED,
                ),
            ]
        ),
    }
    
    # =========================================================================
    # BARRA SUPERIOR (menú minimalista, al estilo de JFLAP)
    # =========================================================================
    txt_resumen = ft.Text("Sin autómata", size=12, color=TEXTO, weight=ft.FontWeight.W_500)
    punto_resumen = ft.Container(width=8, height=8, border_radius=4, bgcolor=TENUE)

    def ir_a(vista_id):
        nonlocal vista_actual
        vista_actual = vista_id
        for vid, columna in vistas.items():
            columna.visible = vid == vista_id
        resaltar_menu(vista_id)
        sincronizar_paneles()
        page.update()

    MENUS = [
        ("Autómata", "editor"),
        (
            "Archivo",
            [
                ("Abrir autómata o lote…", ft.icons.UPLOAD_FILE, abrir_dialogo_abrir),
                ("Panel de archivos", ft.icons.FOLDER_OPEN, "archivos"),
            ],
        ),
        (
            "Simular",
            [
                ("Simulación paso a paso", ft.icons.PLAY_ARROW, "simulacion"),
                ("Cerradura λ y simulación directa", ft.icons.ACCOUNT_TREE, "cerradura"),
                ("Validación en lote", ft.icons.CHECKLIST, "lote"),
            ],
        ),
        (
            "Convertir",
            [
                ("AFN-λ a AFN", ft.icons.CLEANING_SERVICES, "lambda"),
                ("Conversión AFD", ft.icons.MERGE_TYPE, "afd"),
                ("Minimizar AFD", ft.icons.COMPRESS, "minimizar"),
            ],
        ),
        (
            "Expresión regular",
            [
                ("ER a AFN-λ (Thompson)", ft.icons.CODE, "thompson"),
                ("Autómata a ER", ft.icons.TRANSFORM, "a_regex"),
            ],
        ),
        (
            "Autómata de pila",
            [
                ("Definición y editor (AP)", ft.icons.EDIT_NOTE, "pila_def"),
                ("Simulación gráfica (AP)", ft.icons.LAYERS, "pila_sim"),
            ],
        ),
        (
            "Gramática (GIC)",
            [
                ("GIC → Autómata de pila (2.1)", ft.icons.TRANSFORM, "gic_pda"),
            ],
        ),
        (
            "Máquina de Turing",
            [
                ("Definición de la máquina (2.1)", ft.icons.MEMORY, "mt_def"),
                ("Simulación gráfica (2.2)", ft.icons.PLAY_CIRCLE_OUTLINE, "mt_sim"),
            ],
        ),
        ("Herramientas", [("Operaciones avanzadas", ft.icons.CALCULATE, "operaciones")]),
    ]

    refs_menu = {}
    grupo_de_vista = {}

    def resaltar_menu(vista_id):
        activo = grupo_de_vista.get(vista_id)
        for grupo, (contenedor, texto) in refs_menu.items():
            es_activo = grupo == activo
            contenedor.bgcolor = TARJETA_2 if es_activo else None
            texto.color = TEXTO if es_activo else TENUE

    def crear_elemento_menu(grupo, destino):
        texto = ft.Text(grupo, size=13, weight=ft.FontWeight.W_500, color=TENUE)
        if isinstance(destino, str):
            grupo_de_vista[destino] = grupo
            contenedor = ft.Container(
                content=texto,
                padding=ft.padding.symmetric(horizontal=12, vertical=9),
                border_radius=8,
                ink=True,
                on_click=lambda _, v=destino: ir_a(v),
            )
            refs_menu[grupo] = (contenedor, texto)
            return contenedor

        contenedor = ft.Container(
            content=ft.Row(
                [texto, ft.Icon(ft.icons.ARROW_DROP_DOWN, size=18, color=TENUE)],
                spacing=2,
                tight=True,
            ),
            padding=ft.padding.symmetric(horizontal=12, vertical=9),
            border_radius=8,
        )
        refs_menu[grupo] = (contenedor, texto)

        elementos = []
        for texto_item, icono, accion in destino:
            if isinstance(accion, str):
                grupo_de_vista[accion] = grupo
                al_pulsar = lambda _, v=accion: ir_a(v)
            else:
                al_pulsar = lambda _, f=accion: f()
            elementos.append(ft.PopupMenuItem(text=texto_item, icon=icono, on_click=al_pulsar))
        return ft.PopupMenuButton(content=contenedor, items=elementos)

    elementos_barra = [
        ft.Container(
            content=ft.Icon(ft.icons.HUB, size=18, color="#0b1020"),
            width=30,
            height=30,
            border_radius=9,
            bgcolor=ACENTO,
            alignment=ft.alignment.center,
        ),
        ft.Text("Autómatas", size=15, weight=ft.FontWeight.BOLD, color=TEXTO),
        ft.Container(width=14),
    ]
    for grupo, destino in MENUS:
        elementos_barra.append(crear_elemento_menu(grupo, destino))
    elementos_barra += [
        ft.Container(expand=True),
        ft.Container(
            content=ft.Row([punto_resumen, txt_resumen], spacing=8, tight=True),
            padding=ft.padding.symmetric(horizontal=12, vertical=6),
            border_radius=20,
            bgcolor=TARJETA_2,
            border=ft.border.all(1, BORDE),
        ),
        ft.IconButton(
            icon=ft.icons.FOLDER_OPEN,
            icon_size=20,
            icon_color=TENUE,
            tooltip="Abrir autómata o lote",
            on_click=abrir_dialogo_abrir,
        ),
        ft.IconButton(
            icon=ft.icons.SAVE,
            icon_size=20,
            icon_color=TENUE,
            tooltip="Guardar autómata",
            on_click=abrir_dialogo_guardar,
        ),
    ]

    barra_superior = ft.Container(
        content=ft.Row(elementos_barra, spacing=4, vertical_alignment=ft.CrossAxisAlignment.CENTER),
        height=58,
        bgcolor=BARRA,
        padding=ft.padding.symmetric(horizontal=18),
        border=ft.border.only(bottom=ft.BorderSide(1, BORDE)),
    )

    zona_contenido = ft.Container(
        content=ft.Column(list(vistas.values()), spacing=0, expand=True),
        expand=True,
        padding=ft.padding.symmetric(horizontal=28, vertical=22),
    )

    vistas["editor"].visible = True
    resaltar_menu("editor")

    page.add(ft.Column([barra_superior, zona_contenido], spacing=0, expand=True))
    actualizar_vistas_definicion()
    actualizar_vista_pda_definicion(forzar_layout=True)
    actualizar_vista_mt_definicion(forzar_layout=True)

if __name__ == "__main__":
    ft.app(
        target=main,
        view=ft.AppView.WEB_BROWSER,
        upload_dir=os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "uploads")),
        host="0.0.0.0",
        port=8550,
    )