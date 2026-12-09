from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set, Tuple

SIMBOLOS_LAMBDA = {"λ", "ε", "Λ", "lambda", "Lambda", "", None}


def es_lambda_pda(simbolo: Optional[str]) -> bool:
    return simbolo in SIMBOLOS_LAMBDA


def normalizar_simbolo(simbolo: Optional[str]) -> str:
    if simbolo is None:
        return ""
    s = str(simbolo).strip()
    return "" if s in SIMBOLOS_LAMBDA else s


def formato_simbolo(simbolo: Optional[str]) -> str:
    return "λ" if es_lambda_pda(simbolo) else str(simbolo)


def tokenizar_pila(texto: Optional[str], simbolo_inicial: str = "Z") -> List[str]:
    """
    Convierte una cadena de símbolos a apilar en una lista ordenada [tope, ..., fondo].
    Soporta símbolos de un carácter (ej. 'AZ' -> ['A', 'Z']), símbolos separados por
    espacio/coma (ej. 'A Z0' -> ['A', 'Z0']) y el símbolo inicial multicarácter (ej. 'AZ0').
    """
    if es_lambda_pda(texto):
        return []
    limpio = str(texto).strip()
    if not limpio or limpio in SIMBOLOS_LAMBDA:
        return []
    if " " in limpio or "," in limpio:
        partes = [p.strip() for p in limpio.replace(",", " ").split() if p.strip()]
        return [p for p in partes if p not in SIMBOLOS_LAMBDA]
    if simbolo_inicial and limpio == simbolo_inicial:
        return [limpio]
    if simbolo_inicial and len(simbolo_inicial) > 1 and limpio.endswith(simbolo_inicial):
        prefijo = limpio[: -len(simbolo_inicial)]
        return list(prefijo) + [simbolo_inicial]
    return list(limpio)


@dataclass(frozen=True)
class TransicionPDA:
    origen: str
    entrada: str      # "" representa λ
    desapila: str     # "" representa λ (no consulta ni extrae tope)
    destino: str
    apila: str        # "" representa λ (no apila nada); izquierda = nuevo tope

    def etiqueta(self) -> str:
        e = formato_simbolo(self.entrada)
        d = formato_simbolo(self.desapila)
        a = formato_simbolo(self.apila)
        return f"{e}, {d} / {a}"

    def __str__(self) -> str:
        return f"δ({self.origen}, {formato_simbolo(self.entrada)}, {formato_simbolo(self.desapila)}) → ({self.destino}, {formato_simbolo(self.apila)})"


@dataclass
class AutomataPila:
    """
    Modelo de Autómata de Pila (AP).
    Mantiene propiedades compatibles (`estados`, `alfabeto`, `estado_inicial`,
    `estados_aceptacion`, `transiciones`) para reutilizar `PanelDiagrama`.
    """

    estados: Set[str] = field(default_factory=set)
    alfabeto_entrada: Set[str] = field(default_factory=set)
    alfabeto_pila: Set[str] = field(default_factory=set)
    estado_inicial: Optional[str] = None
    simbolo_inicial_pila: str = "Z"
    estados_aceptacion: Set[str] = field(default_factory=set)
    criterio_aceptacion: str = "estado_final"  # "estado_final" | "pila_vacia" | "ambos"
    lista_transiciones: List[TransicionPDA] = field(default_factory=list)

    @property
    def es_pila(self) -> bool:
        return True

    @property
    def alfabeto(self) -> Set[str]:
        return set(self.alfabeto_entrada)

    @property
    def transiciones(self) -> Dict[Tuple[str, Tuple[str, str, str]], Set[str]]:
        """
        Adapta las transiciones al formato {(origen, (entrada, desapila, apila)): {destinos}}
        consumido directamente por `geometria_diagrama` y `PanelDiagrama`.
        """
        mapa: Dict[Tuple[str, Tuple[str, str, str]], Set[str]] = {}
        for t in self.lista_transiciones:
            clave = (t.origen, (t.entrada, t.desapila, t.apila))
            mapa.setdefault(clave, set()).add(t.destino)
        return mapa

    def agregar_estado(self, nombre: str, es_inicial: bool = False, es_final: bool = False) -> None:
        nombre = str(nombre).strip()
        if not nombre:
            raise ValueError("El nombre del estado no puede estar vacío.")
        self.estados.add(nombre)
        if es_inicial or self.estado_inicial is None:
            self.estado_inicial = nombre
        if es_final:
            self.estados_aceptacion.add(nombre)

    def eliminar_estado(self, nombre: str) -> None:
        self.estados.discard(nombre)
        self.estados_aceptacion.discard(nombre)
        if self.estado_inicial == nombre:
            self.estado_inicial = next(iter(sorted(self.estados)), None)
        self.lista_transiciones = [
            t for t in self.lista_transiciones if t.origen != nombre and t.destino != nombre
        ]
        self.recalcular_alfabetos()

    def agregar_transicion(
        self, origen: str, entrada: str, desapila: str, destino: str, apila: str
    ) -> TransicionPDA:
        origen = str(origen).strip()
        destino = str(destino).strip()
        if not origen or not destino:
            raise ValueError("Debes indicar el estado origen y el estado destino.")

        self.estados.add(origen)
        self.estados.add(destino)
        if self.estado_inicial is None:
            self.estado_inicial = origen

        ent_norm = normalizar_simbolo(entrada)
        des_norm = normalizar_simbolo(desapila)
        api_norm = normalizar_simbolo(apila)

        nueva = TransicionPDA(
            origen=origen,
            entrada=ent_norm,
            desapila=des_norm,
            destino=destino,
            apila=api_norm,
        )
        if nueva not in self.lista_transiciones:
            self.lista_transiciones.append(nueva)

        self.recalcular_alfabetos()
        return nueva

    def eliminar_transicion(self, indice: int) -> None:
        if 0 <= indice < len(self.lista_transiciones):
            self.lista_transiciones.pop(indice)
            self.recalcular_alfabetos()

    def recalcular_alfabetos(self) -> None:
        self.alfabeto_entrada = {
            t.entrada for t in self.lista_transiciones if not es_lambda_pda(t.entrada)
        }
        simbolos_pila: Set[str] = set()
        if self.simbolo_inicial_pila:
            simbolos_pila.add(self.simbolo_inicial_pila)
        for t in self.lista_transiciones:
            if not es_lambda_pda(t.desapila):
                simbolos_pila.add(t.desapila)
            for tok in tokenizar_pila(t.apila, self.simbolo_inicial_pila):
                simbolos_pila.add(tok)
        self.alfabeto_pila = simbolos_pila

    def validar(self) -> None:
        if not self.estados:
            raise ValueError("El autómata de pila no tiene estados definidos.")
        if not self.estado_inicial or self.estado_inicial not in self.estados:
            raise ValueError("Debes definir un estado inicial válido.")
        if self.criterio_aceptacion not in {"estado_final", "pila_vacia", "ambos"}:
            raise ValueError("Criterio de aceptación no válido.")
        if self.criterio_aceptacion in {"estado_final", "ambos"} and not self.estados_aceptacion:
            raise ValueError(
                "El criterio requiere al menos un estado final (o cambia el criterio a 'pila_vacia')."
            )

    def cumple_aceptacion(self, estado: str, entrada_pendiente: str, pila: Tuple[str, ...]) -> bool:
        if entrada_pendiente != "":
            return False
        en_final = estado in self.estados_aceptacion
        pila_vacia = len(pila) == 0
        if self.criterio_aceptacion == "estado_final":
            return en_final
        if self.criterio_aceptacion == "pila_vacia":
            return pila_vacia
        return en_final and pila_vacia


@dataclass
class ConfiguracionPDA:
    """Descripción instantánea (ID) de un paso en la simulación del AP."""

    id_config: int
    paso: int
    estado: str
    entrada_pendiente: str
    pila: Tuple[str, ...]  # índice 0 = tope de la pila
    id_padre: Optional[int] = None
    transicion: Optional[TransicionPDA] = None
    es_aceptada: bool = False
    nota: str = ""

    @property
    def tope(self) -> str:
        return self.pila[0] if self.pila else "∅ (vacía)"

    @property
    def pila_texto(self) -> str:
        return " ".join(self.pila) if self.pila else "∅ (pila vacía)"

    @property
    def arista_activa(self) -> Optional[Tuple[str, str]]:
        if self.transicion is None:
            return None
        return (self.transicion.origen, self.transicion.destino)


@dataclass
class ResultadoSimulacionPDA:
    cadena: str
    aceptada: bool
    recorridos: List[List[ConfiguracionPDA]]
    configuraciones_por_paso: Dict[int, List[ConfiguracionPDA]]
    total_configuraciones: int
    limite_alcanzado: bool = False


class SimuladorPDA:
    """Motor de simulación no determinista para Autómatas de Pila."""

    @staticmethod
    def _transiciones_aplicables(
        pda: AutomataPila, estado: str, entrada_pendiente: str, pila: Tuple[str, ...]
    ) -> List[TransicionPDA]:
        aplicables: List[TransicionPDA] = []
        proximo_simbolo = entrada_pendiente[0] if entrada_pendiente else None
        tope_actual = pila[0] if pila else None

        for t in pda.lista_transiciones:
            if t.origen != estado:
                continue
            # Verificar lectura (λ no consume entrada; símbolo normal debe coincidir con el siguiente)
            if not es_lambda_pda(t.entrada):
                if proximo_simbolo is None or t.entrada != proximo_simbolo:
                    continue
            # Verificar tope de pila (λ no exige desapilar; símbolo normal exige coincidencia con el tope)
            if not es_lambda_pda(t.desapila):
                if tope_actual is None or t.desapila != tope_actual:
                    continue
            aplicables.append(t)
        return aplicables

    @staticmethod
    def _aplicar_transicion(
        pda: AutomataPila,
        entrada_pendiente: str,
        pila: Tuple[str, ...],
        transicion: TransicionPDA,
    ) -> Tuple[str, Tuple[str, ...]]:
        nueva_entrada = (
            entrada_pendiente if es_lambda_pda(transicion.entrada) else entrada_pendiente[1:]
        )
        pila_restante = list(pila) if es_lambda_pda(transicion.desapila) else list(pila[1:])
        nuevos_tope = tokenizar_pila(transicion.apila, pda.simbolo_inicial_pila)
        nueva_pila = tuple(nuevos_tope + pila_restante)
        return nueva_entrada, nueva_pila

    @classmethod
    def simular(
        cls,
        pda: AutomataPila,
        cadena: str,
        max_configuraciones: int = 400,
        max_profundidad: int = 60,
        max_altura_pila: int = 40,
    ) -> ResultadoSimulacionPDA:
        pda.validar()

        pila_ini = tuple(tokenizar_pila(pda.simbolo_inicial_pila, pda.simbolo_inicial_pila))
        es_acep_ini = pda.cumple_aceptacion(pda.estado_inicial, cadena, pila_ini)

        raiz = ConfiguracionPDA(
            id_config=0,
            paso=0,
            estado=pda.estado_inicial,
            entrada_pendiente=cadena,
            pila=pila_ini,
            id_padre=None,
            transicion=None,
            es_aceptada=es_acep_ini,
            nota="Configuración inicial",
        )

        nodos: Dict[int, ConfiguracionPDA] = {0: raiz}
        por_paso: Dict[int, List[ConfiguracionPDA]] = {0: [raiz]}
        hojas: List[ConfiguracionPDA] = []

        # Cada elemento en cola: (config, ancestros_vistos)
        cola = deque([(raiz, {(raiz.estado, raiz.entrada_pendiente, raiz.pila)})])
        siguiente_id = 1
        limite_alcanzado = False

        while cola:
            actual, ancestros = cola.popleft()

            if actual.paso >= max_profundidad or len(nodos) >= max_configuraciones:
                limite_alcanzado = True
                hojas.append(actual)
                continue

            aplicables = cls._transiciones_aplicables(
                pda, actual.estado, actual.entrada_pendiente, actual.pila
            )

            if not aplicables:
                if not actual.es_aceptada:
                    actual.nota = (
                        "Sin transiciones aplicables"
                        if actual.entrada_pendiente
                        else "Cadena leída; no cumple criterio de aceptación"
                    )
                hojas.append(actual)
                continue

            hijos_generados = 0
            for t in aplicables:
                nueva_ent, nueva_pila = cls._aplicar_transicion(
                    pda, actual.entrada_pendiente, actual.pila, t
                )
                if len(nueva_pila) > max_altura_pila:
                    limite_alcanzado = True
                    continue

                firma = (t.destino, nueva_ent, nueva_pila)
                if firma in ancestros:
                    # Evita ciclos infinitos en transiciones λ
                    continue

                acep = pda.cumple_aceptacion(t.destino, nueva_ent, nueva_pila)
                hijo = ConfiguracionPDA(
                    id_config=siguiente_id,
                    paso=actual.paso + 1,
                    estado=t.destino,
                    entrada_pendiente=nueva_ent,
                    pila=nueva_pila,
                    id_padre=actual.id_config,
                    transicion=t,
                    es_aceptada=acep,
                    nota="¡Criterio cumplido!" if acep else str(t),
                )
                siguiente_id += 1
                nodos[hijo.id_config] = hijo
                por_paso.setdefault(hijo.paso, []).append(hijo)
                hijos_generados += 1

                cola.append((hijo, ancestros | {firma}))

            if hijos_generados == 0:
                if not actual.es_aceptada:
                    actual.nota = "Ciclo λ o límite de pila detenido"
                hojas.append(actual)

        # Reconstruir recorridos desde la raíz hasta cada hoja o nodo aceptado
        recorridos_raw: List[List[ConfiguracionPDA]] = []
        ids_destino: List[int] = []
        vistos_dest: Set[int] = set()

        # Priorizar configuraciones aceptadas primero
        for cfg in nodos.values():
            if cfg.es_aceptada and cfg.id_config not in vistos_dest:
                ids_destino.append(cfg.id_config)
                vistos_dest.add(cfg.id_config)

        for hoja in hojas:
            if hoja.id_config not in vistos_dest:
                ids_destino.append(hoja.id_config)
                vistos_dest.add(hoja.id_config)

        for dest_id in ids_destino:
            camino: List[ConfiguracionPDA] = []
            curr: Optional[ConfiguracionPDA] = nodos.get(dest_id)
            while curr is not None:
                camino.append(curr)
                curr = nodos.get(curr.id_padre) if curr.id_padre is not None else None
            camino.reverse()
            recorridos_raw.append(camino)

        aceptada_global = any(cfg.es_aceptada for cfg in nodos.values())

        return ResultadoSimulacionPDA(
            cadena=cadena,
            aceptada=aceptada_global,
            recorridos=recorridos_raw if recorridos_raw else [[raiz]],
            configuraciones_por_paso=por_paso,
            total_configuraciones=len(nodos),
            limite_alcanzado=limite_alcanzado,
        )


def crear_ejemplo_anbn_estado_final() -> AutomataPila:
    pda = AutomataPila(
        estados={"q0", "q1", "q2"},
        estado_inicial="q0",
        simbolo_inicial_pila="Z",
        estados_aceptacion={"q2"},
        criterio_aceptacion="estado_final",
    )
    pda.agregar_transicion("q0", "a", "Z", "q0", "AZ")
    pda.agregar_transicion("q0", "a", "A", "q0", "AA")
    pda.agregar_transicion("q0", "b", "A", "q1", "λ")
    pda.agregar_transicion("q1", "b", "A", "q1", "λ")
    pda.agregar_transicion("q1", "λ", "Z", "q2", "Z")
    return pda


def crear_ejemplo_anbn_pila_vacia() -> AutomataPila:
    pda = AutomataPila(
        estados={"q0", "q1"},
        estado_inicial="q0",
        simbolo_inicial_pila="Z",
        estados_aceptacion=set(),
        criterio_aceptacion="pila_vacia",
    )
    pda.agregar_transicion("q0", "a", "Z", "q0", "AZ")
    pda.agregar_transicion("q0", "a", "A", "q0", "AA")
    pda.agregar_transicion("q0", "b", "A", "q1", "λ")
    pda.agregar_transicion("q1", "b", "A", "q1", "λ")
    pda.agregar_transicion("q1", "λ", "Z", "q1", "λ")
    return pda


def crear_ejemplo_palindromo_nd() -> AutomataPila:
    """AP no determinista para palíndromos pares ww^R sobre {a, b} (usa transición λ)."""
    pda = AutomataPila(
        estados={"q0", "q1", "q2"},
        estado_inicial="q0",
        simbolo_inicial_pila="Z",
        estados_aceptacion={"q2"},
        criterio_aceptacion="estado_final",
    )
    # Fase 1: apilar símbolos en q0
    pda.agregar_transicion("q0", "a", "Z", "q0", "aZ")
    pda.agregar_transicion("q0", "b", "Z", "q0", "bZ")
    pda.agregar_transicion("q0", "a", "a", "q0", "aa")
    pda.agregar_transicion("q0", "b", "a", "q0", "ba")
    pda.agregar_transicion("q0", "a", "b", "q0", "ab")
    pda.agregar_transicion("q0", "b", "b", "q0", "bb")
    # Salto no determinista λ hacia la mitad de la palabra
    pda.agregar_transicion("q0", "λ", "Z", "q1", "Z")
    pda.agregar_transicion("q0", "λ", "a", "q1", "a")
    pda.agregar_transicion("q0", "λ", "b", "q1", "b")
    # Fase 2: emparejar segunda mitad
    pda.agregar_transicion("q1", "a", "a", "q1", "λ")
    pda.agregar_transicion("q1", "b", "b", "q1", "λ")
    pda.agregar_transicion("q1", "λ", "Z", "q2", "Z")
    return pda


EJEMPLOS_PDA = {
    "anbn_final": ("L = {aⁿbⁿ | n ≥ 1} (Estado final)", crear_ejemplo_anbn_estado_final),
    "anbn_pila": ("L = {aⁿbⁿ | n ≥ 0} (Pila vacía)", crear_ejemplo_anbn_pila_vacia),
    "wwr_nd": ("L = {wwᴿ | w ∈ {a,b}*} (No determinista λ)", crear_ejemplo_palindromo_nd),
}