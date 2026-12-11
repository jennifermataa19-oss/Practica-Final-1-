from __future__ import annotations

from dataclasses import dataclass, field
import xml.etree.ElementTree as ET


SIMBOLOS_BLANCO_ALIAS = {"", "□", "_", "B", "b", "blank", "BLANK", "λ", "ε", None}
DIRECCIONES_VALIDAS = {"L", "R"}


def normalizar_simbolo_mt(valor: str | None, simbolo_blanco: str = "□") -> str:
    """Normaliza símbolos de cinta/blanco; cadenas vacías o alias de blanco se vuelven `simbolo_blanco`."""
    if valor is None:
        return simbolo_blanco
    txt = str(valor).strip()
    if txt in {"", "□", "_", "blank", "BLANK"}:
        return simbolo_blanco
    return txt


@dataclass(frozen=True)
class TransicionMT:
    """Representa δ(estado_actual, simbolo_cinta) = (estado_siguiente, simbolo_escribir, direccion_movimiento)."""

    estado_actual: str
    simbolo_cinta: str
    estado_siguiente: str
    simbolo_escribir: str
    direccion_movimiento: str  # "L" o "R"

    def etiqueta(self) -> str:
        return f"{self.simbolo_cinta} → {self.simbolo_escribir}, {self.direccion_movimiento}"

    def __str__(self) -> str:
        return (
            f"{self.estado_actual}, {self.simbolo_cinta} > "
            f"{self.estado_siguiente}, {self.simbolo_escribir}, {self.direccion_movimiento}"
        )


@dataclass
class MaquinaTuring:
    """
    Máquina de Turing determinista de una cinta:
        M = (Q, Σ, Γ, δ, q0, B, F)
    Compatible con `PanelDiagrama` de `app.py` (expone `estados`, `alfabeto`,
    `transiciones`, `estado_inicial`, `estados_aceptacion`).
    """

    estados: set[str] = field(default_factory=set)
    alfabeto_entrada: set[str] = field(default_factory=set)  # Σ
    alfabeto_cinta: set[str] = field(default_factory=set)    # Γ
    simbolo_blanco: str = "□"                                # B
    estado_inicial: str = ""                                 # q0
    estados_aceptacion: set[str] = field(default_factory=set)  # F
    lista_transiciones: list[TransicionMT] = field(default_factory=list)
    transiciones: dict[tuple[str, str], set[str]] = field(default_factory=dict)

    @property
    def alfabeto(self) -> set[str]:
        return set(self.alfabeto_cinta)

    # -------------------------------------------------------------------------
    # Validaciones formales del punto 2.1
    # -------------------------------------------------------------------------
    def validar_definicion(self) -> None:
        if not self.simbolo_blanco or len(self.simbolo_blanco) != 1:
            raise ValueError("El símbolo blanco debe ser exactamente un carácter (ej. □, _, B).")

        if self.simbolo_blanco in self.alfabeto_entrada:
            raise ValueError(
                f"El símbolo blanco '{self.simbolo_blanco}' no puede pertenecer al alfabeto de entrada Σ."
            )

        if not self.alfabeto_entrada.issubset(self.alfabeto_cinta):
            faltantes = sorted(self.alfabeto_entrada - self.alfabeto_cinta)
            raise ValueError(
                f"Todo símbolo de entrada debe estar en el alfabeto de cinta Γ. Faltan: {', '.join(faltantes)}."
            )

        if self.simbolo_blanco not in self.alfabeto_cinta:
            raise ValueError(
                f"El símbolo blanco '{self.simbolo_blanco}' debe pertenecer al alfabeto de cinta Γ."
            )

        if self.estado_inicial and self.estado_inicial not in self.estados:
            raise ValueError(f"El estado inicial '{self.estado_inicial}' no pertenece a Q.")

        if not self.estados_aceptacion.issubset(self.estados):
            invalidos = sorted(self.estados_aceptacion - self.estados)
            raise ValueError(f"Estados de aceptación fuera de Q: {', '.join(invalidos)}.")

    def configurar_conjuntos(
        self,
        estados: set[str] | list[str],
        alfabeto_entrada: set[str] | list[str],
        alfabeto_cinta: set[str] | list[str],
        simbolo_blanco: str,
        estado_inicial: str,
        estados_aceptacion: set[str] | list[str],
    ) -> None:
        blanco = (simbolo_blanco or "□").strip()
        if len(blanco) != 1:
            raise ValueError("El símbolo blanco debe ser un único carácter (ej. □, _ o B).")

        q_set = {str(s).strip() for s in estados if str(s).strip()}
        sigma_set = {str(s).strip() for s in alfabeto_entrada if str(s).strip()}
        gamma_set = {str(s).strip() for s in alfabeto_cinta if str(s).strip()}
        q0 = str(estado_inicial or "").strip()
        f_set = {str(s).strip() for s in estados_aceptacion if str(s).strip()}

        if not q_set:
            raise ValueError("El conjunto de estados Q no puede estar vacío.")
        if not q0 or q0 not in q_set:
            raise ValueError("Debes indicar un estado inicial q0 que pertenezca a Q.")
        if not f_set.issubset(q_set):
            raise ValueError("Todos los estados de aceptación F deben pertenecer a Q.")
        if blanco in sigma_set:
            raise ValueError(
                f"El símbolo blanco '{blanco}' no puede pertenecer al alfabeto de entrada Σ."
            )

        gamma_completo = set(gamma_set) | set(sigma_set) | {blanco}

        for s in sigma_set | gamma_completo:
            if len(s) != 1:
                raise ValueError(f"Los símbolos de cinta y entrada deben ser de 1 carácter ('{s}').")

        for t in self.lista_transiciones:
            if t.estado_actual not in q_set or t.estado_siguiente not in q_set:
                raise ValueError(
                    f"La transición '{t}' usa estados que ya no existen en Q."
                )
            if t.simbolo_cinta not in gamma_completo or t.simbolo_escribir not in gamma_completo:
                raise ValueError(
                    f"La transición '{t}' usa símbolos fuera del nuevo alfabeto de cinta Γ."
                )

        self.estados = q_set
        self.alfabeto_entrada = sigma_set
        self.alfabeto_cinta = gamma_completo
        self.simbolo_blanco = blanco
        self.estado_inicial = q0
        self.estados_aceptacion = f_set
        self.validar_definicion()

    # -------------------------------------------------------------------------
    # Captura y validación de transiciones
    # -------------------------------------------------------------------------
    @staticmethod
    def parsear_linea_transicion(
        linea: str, simbolo_blanco: str = "□"
    ) -> TransicionMT:
        texto = (linea or "").strip()
        if not texto:
            raise ValueError("La transición está vacía.")

        if ">" not in texto:
            raise ValueError(
                "Formato inválido. Usa '>' para separar origen y destino: "
                "estado_actual, simbolo_cinta > estado_siguiente, simbolo_escribir, direccion"
            )

        partes_lado = texto.split(">")
        if len(partes_lado) != 2:
            raise ValueError("La transición debe contener exactamente un símbolo '>'.")

        izq = [p.strip() for p in partes_lado[0].split(",")]
        der = [p.strip() for p in partes_lado[1].split(",")]

        if len(izq) != 2 or len(der) != 3:
            raise ValueError(
                "Formato esperado: estado_actual, símbolo_cinta > estado_siguiente, símbolo_escribir, dirección (L o R)."
            )

        est_act, simb_lee_raw = izq
        est_sig, simb_esc_raw, dir_raw = der

        if not est_act or not est_sig:
            raise ValueError("Debes especificar estado_actual y estado_siguiente.")

        simb_lee = normalizar_simbolo_mt(simb_lee_raw, simbolo_blanco)
        simb_esc = normalizar_simbolo_mt(simb_esc_raw, simbolo_blanco)
        direccion = dir_raw.upper()

        if direccion not in DIRECCIONES_VALIDAS:
            raise ValueError(
                f"Dirección inválida '{dir_raw}'. En una cinta única solo se permite 'L' o 'R'."
            )

        return TransicionMT(
            estado_actual=est_act,
            simbolo_cinta=simb_lee,
            estado_siguiente=est_sig,
            simbolo_escribir=simb_esc,
            direccion_movimiento=direccion,
        )

    def agregar_transicion(
        self,
        estado_actual: str,
        simbolo_cinta: str,
        estado_siguiente: str,
        simbolo_escribir: str,
        direccion_movimiento: str,
    ) -> TransicionMT:
        est_act = (estado_actual or "").strip()
        est_sig = (estado_siguiente or "").strip()
        simb_lee = normalizar_simbolo_mt(simbolo_cinta, self.simbolo_blanco)
        simb_esc = normalizar_simbolo_mt(simbolo_escribir, self.simbolo_blanco)
        direccion = (direccion_movimiento or "").strip().upper()

        if est_act not in self.estados:
            raise ValueError(f"El estado actual '{est_act}' no pertenece a Q.")
        if est_sig not in self.estados:
            raise ValueError(f"El estado siguiente '{est_sig}' no pertenece a Q.")

        if simb_lee not in self.alfabeto_cinta:
            raise ValueError(
                f"El símbolo leído '{simb_lee}' no pertenece al alfabeto de cinta Γ = {sorted(self.alfabeto_cinta)}."
            )
        if simb_esc not in self.alfabeto_cinta:
            raise ValueError(
                f"El símbolo a escribir '{simb_esc}' no pertenece al alfabeto de cinta Γ = {sorted(self.alfabeto_cinta)}."
            )

        if direccion not in DIRECCIONES_VALIDAS:
            raise ValueError(
                f"Dirección inválida '{direccion_movimiento}'. Solo se permite 'L' (izquierda) o 'R' (derecha)."
            )

        for t in self.lista_transiciones:
            if t.estado_actual == est_act and t.simbolo_cinta == simb_lee:
                raise ValueError(
                    f"Determinismo violado: ya existe una transición para ({est_act}, {simb_lee}) → ({t})."
                )

        nueva = TransicionMT(
            estado_actual=est_act,
            simbolo_cinta=simb_lee,
            estado_siguiente=est_sig,
            simbolo_escribir=simb_esc,
            direccion_movimiento=direccion,
        )
        self.lista_transiciones.append(nueva)
        self._reconstruir_mapa_diagrama()
        return nueva

    def agregar_transicion_desde_texto(self, linea: str) -> TransicionMT:
        t = self.parsear_linea_transicion(linea, self.simbolo_blanco)
        return self.agregar_transicion(
            estado_actual=t.estado_actual,
            simbolo_cinta=t.simbolo_cinta,
            estado_siguiente=t.estado_siguiente,
            simbolo_escribir=t.simbolo_escribir,
            direccion_movimiento=t.direccion_movimiento,
        )

    def eliminar_transicion(self, indice: int) -> None:
        if 0 <= indice < len(self.lista_transiciones):
            self.lista_transiciones.pop(indice)
            self._reconstruir_mapa_diagrama()

    def buscar_transicion(self, estado: str, simbolo: str) -> TransicionMT | None:
        for t in self.lista_transiciones:
            if t.estado_actual == estado and t.simbolo_cinta == simbolo:
                return t
        return None

    def _reconstruir_mapa_diagrama(self) -> None:
        mapa: dict[tuple[str, str], set[str]] = {}
        for t in self.lista_transiciones:
            clave = (t.estado_actual, t.etiqueta())
            mapa.setdefault(clave, set()).add(t.estado_siguiente)
        self.transiciones = mapa

    # -------------------------------------------------------------------------
    # Importación desde archivos .jff de JFLAP (Máquina de Turing de 1 cinta)
    # -------------------------------------------------------------------------
    @classmethod
    def cargar_desde_jff(cls, ruta_archivo: str, simbolo_blanco: str = "□") -> MaquinaTuring:
        tree = ET.parse(ruta_archivo)
        root = tree.getroot()

        tipo_elem = root.find("type")
        if tipo_elem is not None and tipo_elem.text:
            tipo = tipo_elem.text.strip().lower()
            if tipo != "turing":
                raise ValueError(
                    f"El archivo .jff es de tipo '{tipo}', no una Máquina de Turing de una cinta ('turing')."
                )

        contenedor = root.find("automaton")
        if contenedor is None:
            contenedor = root

        tapes_elem = root.find("tapes")
        if tapes_elem is not None and tapes_elem.text and tapes_elem.text.strip() != "1":
            raise ValueError(
                f"El archivo .jff tiene {tapes_elem.text.strip()} cintas; solo se admiten máquinas de 1 cinta."
            )

        id_a_nombre: dict[str, str] = {}
        estados: set[str] = set()
        estado_inicial = ""
        estados_aceptacion: set[str] = set()

        for st in contenedor.findall("state"):
            st_id = st.attrib.get("id", "").strip()
            nombre = (st.attrib.get("name") or f"q{st_id}").strip()
            if not st_id:
                continue
            id_a_nombre[st_id] = nombre
            estados.add(nombre)
            if st.find("initial") is not None:
                estado_inicial = nombre
            if st.find("final") is not None:
                estados_aceptacion.add(nombre)

        if not estados:
            raise ValueError("El archivo .jff no contiene estados.")
        if not estado_inicial:
            raise ValueError("El archivo .jff no define un estado inicial (<initial/>).")

        transiciones_raw: list[tuple[str, str, str, str, str]] = []
        simbolos_usados: set[str] = set()

        for tr in contenedor.findall("transition"):
            if tr.attrib.get("tape") not in (None, "1"):
                raise ValueError("El archivo .jff contiene transiciones multicinta.")

            from_el = tr.find("from")
            to_el = tr.find("to")
            read_el = tr.find("read")
            write_el = tr.find("write")
            move_el = tr.find("move")

            if from_el is None or to_el is None or move_el is None:
                raise ValueError("Transición incompleta en el archivo .jff.")

            id_origen = (from_el.text or "").strip()
            id_destino = (to_el.text or "").strip()
            if id_origen not in id_a_nombre or id_destino not in id_a_nombre:
                raise ValueError("La transición referencia un ID de estado inexistente en el .jff.")

            origen = id_a_nombre[id_origen]
            destino = id_a_nombre[id_destino]

            lee_txt = (read_el.text if read_el is not None and read_el.text is not None else "").strip()
            esc_txt = (write_el.text if write_el is not None and write_el.text is not None else "").strip()
            mov_txt = (move_el.text or "").strip().upper()

            lee = normalizar_simbolo_mt(lee_txt, simbolo_blanco)
            esc = normalizar_simbolo_mt(esc_txt, simbolo_blanco)

            if mov_txt == "S":
                raise ValueError(
                    "El archivo .jff contiene movimiento estacionario ('S'). "
                    "Solo se permiten movimientos L o R."
                )
            if mov_txt not in DIRECCIONES_VALIDAS:
                raise ValueError(f"Dirección de movimiento inválida en .jff: '{mov_txt}'.")

            simbolos_usados.add(lee)
            simbolos_usados.add(esc)
            transiciones_raw.append((origen, lee, destino, esc, mov_txt))

        alfabeto_cinta = set(simbolos_usados) | {simbolo_blanco}
        alfabeto_entrada = {
            s for s in simbolos_usados if s != simbolo_blanco and not s.isupper()
        }
        if not alfabeto_entrada:
            alfabeto_entrada = {s for s in simbolos_usados if s != simbolo_blanco}

        mt = cls()
        mt.configurar_conjuntos(
            estados=estados,
            alfabeto_entrada=alfabeto_entrada,
            alfabeto_cinta=alfabeto_cinta,
            simbolo_blanco=simbolo_blanco,
            estado_inicial=estado_inicial,
            estados_aceptacion=estados_aceptacion,
        )
        for o, l, d, e, m in transiciones_raw:
            mt.agregar_transicion(o, l, d, e, m)

        return mt

    def resumen_formal(self) -> str:
        fmt = lambda c: "{" + ", ".join(sorted(c)) + "}" if c else "∅"
        return (
            "Definición Formal de la Máquina de Turing M = (Q, Σ, Γ, δ, q₀, B, F):\n"
            f"• Q  = {fmt(self.estados)}\n"
            f"• Σ  = {fmt(self.alfabeto_entrada)}\n"
            f"• Γ  = {fmt(self.alfabeto_cinta)}\n"
            f"• q₀ = {self.estado_inicial or '∅'}\n"
            f"• B  = {self.simbolo_blanco}\n"
            f"• F  = {fmt(self.estados_aceptacion)}\n"
            f"• |δ| = {len(self.lista_transiciones)} transiciones"
        )


# =============================================================================
# PUNTO 2.2 · SIMULADOR GRÁFICO CON CINTA INFINITA Y LÍMITE DE PASOS
# =============================================================================
@dataclass(frozen=True)
class PasoSimulacionMT:
    """Instantánea completa de una configuración de la Máquina de Turing."""

    paso: int
    estado: str
    cinta: tuple[str, ...]               # Ventana dinámica de celdas visibles (crece hacia ambos lados)
    indice_inicio_cinta: int             # Índice real de cinta[0]
    posicion_cabezal: int                # Índice real donde está parada la cabeza
    simbolo_bajo_cabezal: str
    transicion_aplicada: TransicionMT | None  # Transición que llevó a este paso
    operacion_texto: str                 # Descripción legible de lo ocurrido
    descripcion_instantanea: str         # Notación formal: u q v
    arista_activa: tuple[str, str] | None


@dataclass
class ResultadoSimulacionMT:
    """Resultado global de ejecutar la Máquina de Turing sobre una cadena."""

    cadena_entrada: str
    estado_resultado: str                # "ACEPTADA" | "RECHAZADA" | "INCONCLUSO"
    mensaje_final: str
    pasos: list[PasoSimulacionMT]
    limite_pasos: int
    pasos_ejecutados: int


class SimuladorMT:
    """Ejecuta una Máquina de Turing paso a paso con cinta infinita hacia ambos lados."""

    @staticmethod
    def _formatear_di(
        cinta_map: dict[int, str],
        pos_cabezal: int,
        estado: str,
        blanco: str,
    ) -> str:
        """
        Construye la Descripción Instantánea (ID): u q v
        donde `u` es el contenido no blanco a la izquierda del cabezal,
        `q` es el estado actual, y `v` empieza con el símbolo bajo el cabezal.
        """
        claves_no_blancas = [idx for idx, val in cinta_map.items() if val != blanco]
        min_idx = min(claves_no_blancas + [pos_cabezal])
        max_idx = max(claves_no_blancas + [pos_cabezal])

        izq = "".join(cinta_map.get(i, blanco) for i in range(min_idx, pos_cabezal))
        der = "".join(cinta_map.get(i, blanco) for i in range(pos_cabezal, max_idx + 1))
        return f"{izq}[{estado}]{der}"

    @staticmethod
    def _construir_ventana_cinta(
        cinta_map: dict[int, str],
        pos_cabezal: int,
        blanco: str,
        margen_extra: int = 1,
    ) -> tuple[tuple[str, ...], int]:
        """
        Devuelve la secuencia contigua de celdas desde el extremo izquierdo visitado/no blanco
        hasta el extremo derecho visitado/no blanco, creciendo automáticamente hacia ambos lados
        conforme la cabeza alcanza celdas en blanco.
        """
        indices_relevantes = list(cinta_map.keys()) + [pos_cabezal]
        min_idx = min(indices_relevantes) - margen_extra
        max_idx = max(indices_relevantes) + margen_extra
        celdas = tuple(cinta_map.get(i, blanco) for i in range(min_idx, max_idx + 1))
        return celdas, min_idx

    @classmethod
    def simular(
        cls,
        mt: MaquinaTuring,
        cadena: str,
        limite_pasos: int = 200,
    ) -> ResultadoSimulacionMT:
        if not mt.estados or not mt.estado_inicial:
            raise ValueError("La Máquina de Turing no tiene estados o estado inicial definido.")

        if limite_pasos < 1:
            raise ValueError("El límite de pasos debe ser un entero mayor o igual a 1.")

        mt.validar_definicion()

        cadena_limpia = (cadena or "").strip()
        for ch in cadena_limpia:
            if ch not in mt.alfabeto_entrada:
                raise ValueError(
                    f"El símbolo '{ch}' de la cadena no pertenece al alfabeto de entrada Σ = {sorted(mt.alfabeto_entrada)}."
                )

        blanco = mt.simbolo_blanco
        cinta_map: dict[int, str] = {}
        if cadena_limpia:
            for idx, ch in enumerate(cadena_limpia):
                cinta_map[idx] = ch
        else:
            cinta_map[0] = blanco

        estado_actual = mt.estado_inicial
        pos_cabezal = 0

        celdas_0, ini_0 = cls._construir_ventana_cinta(cinta_map, pos_cabezal, blanco)
        simb_0 = cinta_map.get(pos_cabezal, blanco)
        pasos: list[PasoSimulacionMT] = [
            PasoSimulacionMT(
                paso=0,
                estado=estado_actual,
                cinta=celdas_0,
                indice_inicio_cinta=ini_0,
                posicion_cabezal=pos_cabezal,
                simbolo_bajo_cabezal=simb_0,
                transicion_aplicada=None,
                operacion_texto="Configuración inicial (cabeza en celda 0)",
                descripcion_instantanea=cls._formatear_di(cinta_map, pos_cabezal, estado_actual, blanco),
                arista_activa=None,
            )
        ]

        pasos_ejecutados = 0
        while pasos_ejecutados < limite_pasos:
            # Si ya estamos en estado de aceptación, la MT se detiene aceptando
            if estado_actual in mt.estados_aceptacion:
                return ResultadoSimulacionMT(
                    cadena_entrada=cadena_limpia,
                    estado_resultado="ACEPTADA",
                    mensaje_final=(
                        f"¡CADENA ACEPTADA! ('{cadena_limpia or blanco}') — "
                        f"La máquina se detuvo en el estado de aceptación '{estado_actual}' tras {pasos_ejecutados} paso(s)."
                    ),
                    pasos=pasos,
                    limite_pasos=limite_pasos,
                    pasos_ejecutados=pasos_ejecutados,
                )

            simbolo_actual = cinta_map.get(pos_cabezal, blanco)
            trans = mt.buscar_transicion(estado_actual, simbolo_actual)

            # Sin transición definida fuera de F -> parada por rechazo
            if trans is None:
                return ResultadoSimulacionMT(
                    cadena_entrada=cadena_limpia,
                    estado_resultado="RECHAZADA",
                    mensaje_final=(
                        f"CADENA RECHAZADA ('{cadena_limpia or blanco}') — "
                        f"Sin transición definida δ({estado_actual}, {simbolo_actual}) en el paso {pasos_ejecutados}."
                    ),
                    pasos=pasos,
                    limite_pasos=limite_pasos,
                    pasos_ejecutados=pasos_ejecutados,
                )

            # Aplicar transición: escribir, mover cabezal y cambiar estado
            cinta_map[pos_cabezal] = trans.simbolo_escribir
            pos_cabezal += -1 if trans.direccion_movimiento == "L" else 1
            # Materializamos la nueva celda si aún no había sido visitada (expansión hacia ambos lados)
            if pos_cabezal not in cinta_map:
                cinta_map[pos_cabezal] = blanco

            estado_anterior = estado_actual
            estado_actual = trans.estado_siguiente
            pasos_ejecutados += 1

            celdas_k, ini_k = cls._construir_ventana_cinta(cinta_map, pos_cabezal, blanco)
            simb_k = cinta_map.get(pos_cabezal, blanco)
            dir_legible = "Izquierda (L)" if trans.direccion_movimiento == "L" else "Derecha (R)"

            pasos.append(
                PasoSimulacionMT(
                    paso=pasos_ejecutados,
                    estado=estado_actual,
                    cinta=celdas_k,
                    indice_inicio_cinta=ini_k,
                    posicion_cabezal=pos_cabezal,
                    simbolo_bajo_cabezal=simb_k,
                    transicion_aplicada=trans,
                    operacion_texto=(
                        f"Leyó '{trans.simbolo_cinta}', escribió '{trans.simbolo_escribir}', "
                        f"movió {dir_legible} → {estado_actual}"
                    ),
                    descripcion_instantanea=cls._formatear_di(
                        cinta_map, pos_cabezal, estado_actual, blanco
                    ),
                    arista_activa=(estado_anterior, estado_actual),
                )
            )

        # Verificamos si justo en el último paso permitido alcanzó un estado de aceptación
        if estado_actual in mt.estados_aceptacion:
            return ResultadoSimulacionMT(
                cadena_entrada=cadena_limpia,
                estado_resultado="ACEPTADA",
                mensaje_final=(
                    f"¡CADENA ACEPTADA! ('{cadena_limpia or blanco}') — "
                    f"Alcanzó el estado de aceptación '{estado_actual}' en el paso {pasos_ejecutados}."
                ),
                pasos=pasos,
                limite_pasos=limite_pasos,
                pasos_ejecutados=pasos_ejecutados,
            )

        # Si se alcanzó el límite sin detenerse -> INCONCLUSO (no rechazo)
        return ResultadoSimulacionMT(
            cadena_entrada=cadena_limpia,
            estado_resultado="INCONCLUSO",
            mensaje_final=(
                f"RESULTADO INCONCLUSO ('{cadena_limpia or blanco}') — "
                f"Se alcanzó el límite configurado de {limite_pasos} pasos sin que la máquina se detuviera (posible ciclo infinito)."
            ),
            pasos=pasos,
            limite_pasos=limite_pasos,
            pasos_ejecutados=pasos_ejecutados,
        )


# =============================================================================
# EJEMPLOS PRECARGADOS PARA PRUEBAS RÁPIDAS EN LA INTERFAZ
# =============================================================================
def _ejemplo_anbn() -> MaquinaTuring:
    """MT clásica que reconoce L = { a^n b^n | n >= 1 }."""
    mt = MaquinaTuring()
    mt.configurar_conjuntos(
        estados={"q0", "q1", "q2", "q3", "q4"},
        alfabeto_entrada={"a", "b"},
        alfabeto_cinta={"a", "b", "X", "Y", "□"},
        simbolo_blanco="□",
        estado_inicial="q0",
        estados_aceptacion={"q4"},
    )
    reglas = [
        "q0, a > q1, X, R",
        "q0, Y > q3, Y, R",
        "q1, a > q1, a, R",
        "q1, Y > q1, Y, R",
        "q1, b > q2, Y, L",
        "q2, a > q2, a, L",
        "q2, Y > q2, Y, L",
        "q2, X > q0, X, R",
        "q3, Y > q3, Y, R",
        "q3, □ > q4, □, R",
    ]
    for r in reglas:
        mt.agregar_transicion_desde_texto(r)
    return mt


def _ejemplo_complemento_binario() -> MaquinaTuring:
    """MT que invierte bits (0 ↔ 1) y acepta al llegar al blanco."""
    mt = MaquinaTuring()
    mt.configurar_conjuntos(
        estados={"q0", "qf"},
        alfabeto_entrada={"0", "1"},
        alfabeto_cinta={"0", "1", "□"},
        simbolo_blanco="□",
        estado_inicial="q0",
        estados_aceptacion={"qf"},
    )
    mt.agregar_transicion_desde_texto("q0, 0 > q0, 1, R")
    mt.agregar_transicion_desde_texto("q0, 1 > q0, 0, R")
    mt.agregar_transicion_desde_texto("q0, □ > qf, □, L")
    return mt


def _ejemplo_bucle_infinito() -> MaquinaTuring:
    """MT de prueba que entra en ciclo infinito para demostrar el límite de pasos (INCONCLUSO)."""
    mt = MaquinaTuring()
    mt.configurar_conjuntos(
        estados={"q0", "q1", "qf"},
        alfabeto_entrada={"a"},
        alfabeto_cinta={"a", "□"},
        simbolo_blanco="□",
        estado_inicial="q0",
        estados_aceptacion={"qf"},
    )
    mt.agregar_transicion_desde_texto("q0, a > q1, a, R")
    mt.agregar_transicion_desde_texto("q1, □ > q0, □, L")
    return mt


EJEMPLOS_MT = {
    "anbn": ("Lenguaje aⁿbⁿ (n ≥ 1)", _ejemplo_anbn),
    "comp_bin": ("Complemento binario (0 ↔ 1)", _ejemplo_complemento_binario),
    "bucle": ("Prueba de no detención (ciclo infinito)", _ejemplo_bucle_infinito),
}