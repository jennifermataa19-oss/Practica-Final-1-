from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set, Tuple

from automata_pila import AutomataPila, TransicionPDA, SIMBOLOS_LAMBDA

SIMBOLOS_EPSILON_GIC = SIMBOLOS_LAMBDA | {"eps", "EPS", "epsilon", "Epsilon"}
PATRON_VARIABLE = re.compile(r"^(?:[A-Z][0-9']*|<[^>\s]+>)$")
TOKENIZER_DERECHA = re.compile(r"[A-Z][0-9']*|<[^>\s]+>|[^\s]")


def es_epsilon_gic(token: Optional[str]) -> bool:
    return token is None or str(token).strip() in SIMBOLOS_EPSILON_GIC


def es_variable_valida(simbolo: str) -> bool:
    return bool(PATRON_VARIABLE.match(simbolo.strip()))


def _formatear_secuencia_pila(simbolos: Tuple[str, ...]) -> str:
    """
    Devuelve la cadena a apilar compatible con `tokenizar_pila`:
    - Si todos los símbolos son de 1 carácter: 'aSb'
    - Si hay símbolos multicarácter (ej. E', S1): 'a E' b'
    - Si está vacía: '' (representa λ)
    """
    if not simbolos:
        return ""
    if any(len(s) > 1 for s in simbolos):
        return " ".join(simbolos)
    return "".join(simbolos)


@dataclass(frozen=True)
class ProduccionGIC:
    variable: str
    cuerpo: Tuple[str, ...]  # () representa λ

    @property
    def es_lambda(self) -> bool:
        return len(self.cuerpo) == 0

    @property
    def cuerpo_texto(self) -> str:
        if not self.cuerpo:
            return "λ"
        if any(len(s) > 1 for s in self.cuerpo):
            return " ".join(self.cuerpo)
        return "".join(self.cuerpo)

    def __str__(self) -> str:
        return f"{self.variable} → {self.cuerpo_texto}"


@dataclass
class GramaticaIndependienteContexto:
    variables: Set[str] = field(default_factory=set)
    terminales: Set[str] = field(default_factory=set)
    producciones: List[ProduccionGIC] = field(default_factory=list)
    simbolo_inicial: Optional[str] = None

    @classmethod
    def desde_texto(
        cls, texto: str, simbolo_inicial_forzado: Optional[str] = None
    ) -> "GramaticaIndependienteContexto":
        if not texto or not texto.strip():
            raise ValueError("Introduce al menos una producción para la gramática.")

        producciones: List[ProduccionGIC] = []
        variables_izq: Set[str] = set()
        simbolos_derecha: List[str] = []
        primera_variable: Optional[str] = None

        for num_linea, linea_raw in enumerate(texto.splitlines(), start=1):
            linea = linea_raw.strip()
            if not linea or linea.startswith("#") or linea.startswith("//"):
                continue

            # Permitir varias reglas separadas por ';' en la misma línea
            subreglas = [r.strip() for r in linea.split(";") if r.strip()]
            for regla in subreglas:
                partes = re.split(r"\s*(?:->|→|::=|=>)\s*", regla, maxsplit=1)
                if len(partes) != 2:
                    raise ValueError(
                        f"Línea {num_linea}: formato inválido en '{regla}'. Usa 'A -> α'."
                    )

                izq, der = partes[0].strip(), partes[1].strip()
                if not izq:
                    raise ValueError(
                        f"Línea {num_linea}: falta la variable en el lado izquierdo de '{regla}'."
                    )

                if " " in izq or not es_variable_valida(izq):
                    raise ValueError(
                        f"Línea {num_linea}: '{izq}' no es válido. Debe haber una sola variable "
                        f"en el lado izquierdo (ej. S, A, B, E')."
                    )

                if not der:
                    raise ValueError(
                        f"Línea {num_linea}: el lado derecho de '{izq} ->' está vacío. "
                        f"Usa 'λ' o 'ε' para la cadena vacía."
                    )

                if primera_variable is None:
                    primera_variable = izq
                variables_izq.add(izq)

                alternativas = [alt.strip() for alt in der.split("|")]
                for alt in alternativas:
                    if es_epsilon_gic(alt):
                        prod = ProduccionGIC(variable=izq, cuerpo=())
                    else:
                        tokens = (
                            [t for t in alt.split() if t]
                            if " " in alt
                            else TOKENIZER_DERECHA.findall(alt)
                        )
                        tokens_limpios = tuple(
                            t for t in tokens if not es_epsilon_gic(t)
                        )
                        prod = ProduccionGIC(variable=izq, cuerpo=tokens_limpios)
                        simbolos_derecha.extend(tokens_limpios)

                    if prod not in producciones:
                        producciones.append(prod)

        if not producciones:
            raise ValueError("No se encontraron producciones válidas en el texto.")

        variables: Set[str] = set(variables_izq)
        terminales: Set[str] = set()
        for sym in simbolos_derecha:
            if sym in variables_izq or es_variable_valida(sym):
                variables.add(sym)
            else:
                terminales.add(sym)

        inicial = (simbolo_inicial_forzado or "").strip() or primera_variable
        if inicial not in variables:
            raise ValueError(
                f"El símbolo inicial '{inicial}' no pertenece al conjunto de variables V = {{{', '.join(sorted(variables))}}}."
            )

        return cls(
            variables=variables,
            terminales=terminales,
            producciones=producciones,
            simbolo_inicial=inicial,
        )


@dataclass
class CorrespondenciaProduccion:
    produccion: ProduccionGIC
    transicion: TransicionPDA
    explicacion: str


@dataclass
class CorrespondenciaLectura:
    terminal: str
    transicion: TransicionPDA
    explicacion: str


@dataclass
class ResultadoConversionGIC:
    gramatica: GramaticaIndependienteContexto
    pda: AutomataPila
    modo_aceptacion: str  # "pila_vacia" | "estado_final"
    criterio_titulo: str
    criterio_detalle: str
    correspondencia_producciones: List[CorrespondenciaProduccion]
    transiciones_lectura: List[CorrespondenciaLectura]
    transiciones_auxiliares: List[Tuple[TransicionPDA, str]]


class ConversorGICaPDA:
    """
    Convierte una Gramática Independiente del Contexto G = (V, T, P, S)
    en un Autómata de Pila equivalente M reutilizando `AutomataPila`.
    """

    @staticmethod
    def convertir(
        gramatica: GramaticaIndependienteContexto,
        modo_aceptacion: str = "pila_vacia",
    ) -> ResultadoConversionGIC:
        if not gramatica.producciones or not gramatica.simbolo_inicial:
            raise ValueError("La gramática debe tener un símbolo inicial y al menos una producción.")

        if modo_aceptacion not in {"pila_vacia", "estado_final"}:
            raise ValueError("Modo de aceptación no soportado. Usa 'pila_vacia' o 'estado_final'.")

        corresp_prod: List[CorrespondenciaProduccion] = []
        corresp_lect: List[CorrespondenciaLectura] = []
        auxiliares: List[Tuple[TransicionPDA, str]] = []

        if modo_aceptacion == "pila_vacia":
            estado_trabajo = "q"
            pda = AutomataPila(
                estados={estado_trabajo},
                estado_inicial=estado_trabajo,
                simbolo_inicial_pila=gramatica.simbolo_inicial,
                estados_aceptacion=set(),
                criterio_aceptacion="pila_vacia",
            )
            criterio_titulo = "Aceptación por pila vacía (F = ∅)"
            criterio_detalle = (
                f"El AP inicia en '{estado_trabajo}' con '{gramatica.simbolo_inicial}' en la pila. "
                "Una cadena w es aceptada si se consume por completo y la pila queda totalmente vacía (∅)."
            )
        else:
            # Construcción de 3 estados (q0 -> q1 -> q2) con marcador de fondo de pila
            marcador_fondo = (
                "Z₀"
                if "Z" in (gramatica.variables | gramatica.terminales)
                else "Z"
            )
            estado_trabajo = "q1"
            pda = AutomataPila(
                estados={"q0", "q1", "q2"},
                estado_inicial="q0",
                simbolo_inicial_pila=marcador_fondo,
                estados_aceptacion={"q2"},
                criterio_aceptacion="estado_final",
            )
            apila_inicio = _formatear_secuencia_pila(
                (gramatica.simbolo_inicial, marcador_fondo)
            )
            t_ini = pda.agregar_transicion("q0", "", marcador_fondo, "q1", apila_inicio)
            t_fin = pda.agregar_transicion("q1", "", marcador_fondo, "q2", marcador_fondo)
            auxiliares.append(
                (
                    t_ini,
                    f"Inicialización: apila el símbolo inicial '{gramatica.simbolo_inicial}' sobre el fondo '{marcador_fondo}'.",
                )
            )
            auxiliares.append(
                (
                    t_fin,
                    f"Finalización: al descubrir el marcador de fondo '{marcador_fondo}', pasa al estado final q2.",
                )
            )
            criterio_titulo = "Aceptación por estado final (F = {q2})"
            criterio_detalle = (
                f"El AP inicia en q0 con marcador '{marcador_fondo}', apila '{gramatica.simbolo_inicial}' en q1 "
                "y acepta cuando consume toda la cadena y alcanza el estado final q2."
            )

        # 1. Por cada producción A -> α, crear transición λ: δ(q, λ, A) -> (q, α)
        for prod in gramatica.producciones:
            apila_str = _formatear_secuencia_pila(prod.cuerpo)
            t = pda.agregar_transicion(
                origen=estado_trabajo,
                entrada="",
                desapila=prod.variable,
                destino=estado_trabajo,
                apila=apila_str,
            )
            if prod.es_lambda:
                desc = (
                    f"Sin leer entrada (λ), desapila '{prod.variable}' y no apila nada (λ)."
                )
            else:
                desc = (
                    f"Sin leer entrada (λ), sustituye '{prod.variable}' en el tope por '{prod.cuerpo_texto}' "
                    f"(tope: '{prod.cuerpo[0]}')."
                )
            corresp_prod.append(
                CorrespondenciaProduccion(
                    produccion=prod,
                    transicion=t,
                    explicacion=desc,
                )
            )

        # 2. Por cada terminal a ∈ T, crear transición de lectura: δ(q, a, a) -> (q, λ)
        for terminal in sorted(gramatica.terminales):
            t = pda.agregar_transicion(
                origen=estado_trabajo,
                entrada=terminal,
                desapila=terminal,
                destino=estado_trabajo,
                apila="",
            )
            corresp_lect.append(
                CorrespondenciaLectura(
                    terminal=terminal,
                    transicion=t,
                    explicacion=f"Lee '{terminal}' de la entrada y desapila '{terminal}' del tope.",
                )
            )

        pda.recalcular_alfabetos()

        return ResultadoConversionGIC(
            gramatica=gramatica,
            pda=pda,
            modo_aceptacion=modo_aceptacion,
            criterio_titulo=criterio_titulo,
            criterio_detalle=criterio_detalle,
            correspondencia_producciones=corresp_prod,
            transiciones_lectura=corresp_lect,
            transiciones_auxiliares=auxiliares,
        )


EJEMPLOS_GIC = {
    "anbn": (
        "L = {aⁿbⁿ | n ≥ 1}",
        "S",
        "S -> aSb | ab",
    ),
    "palindromos": (
        "Palíndromos pares {wwᴿ | w ∈ {a,b}*}",
        "S",
        "S -> aSa | bSb | λ",
    ),
    "parentesis": (
        "Paréntesis balanceados",
        "S",
        "S -> (S)S | λ",
    ),
    "aritmetica": (
        "Expresiones aritméticas (E, T, F)",
        "E",
        "E -> E+T | T\nT -> T*F | F\nF -> (E) | a",
    ),
}