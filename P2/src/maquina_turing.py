from __future__ import annotations

from dataclasses import dataclass, field
import re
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

    # -------------------------------------------------------------------------
    # Propiedades de compatibilidad con PanelDiagrama en app.py
    # -------------------------------------------------------------------------
    @property
    def alfabeto(self) -> set[str]:
        return set(self.alfabeto_cinta)

    # -------------------------------------------------------------------------
    # Validaciones formales del punto 2.1
    # -------------------------------------------------------------------------
    def validar_definicion(self) -> None:
        """Valida las restricciones formales de la Máquina de Turing."""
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
        """Define Q, Σ, Γ, B, q0 y F verificando todas las restricciones del enunciado."""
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

        # Garantizamos que Σ ∪ {B} ⊆ Γ
        gamma_completo = set(gamma_set) | set(sigma_set) | {blanco}

        for s in sigma_set | gamma_completo:
            if len(s) != 1:
                raise ValueError(f"Los símbolos de cinta y entrada deben ser de 1 carácter ('{s}').")

        # Si ya había transiciones cargadas, verificar que sigan siendo válidas bajo la nueva definición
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
        """
        Parsea el formato exacto:
            estado_actual, simbolo_cinta > estado_siguiente, simbolo_escribir, direccion_movimiento
        Ejemplo:
            q0, a > q1, X, R
        """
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
        """Agrega una transición validando Q, Γ, dirección L/R y determinismo."""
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

        # Determinismo: no puede haber dos transiciones para (estado_actual, simbolo_cinta)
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
        """Captura una transición en el formato 'q0, a > q1, X, R' y la valida."""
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
        """
        Importa una Máquina de Turing de una cinta desde un archivo .jff de JFLAP (<type>turing</type>).
        """
        tree = ET.parse(ruta_archivo)
        root = tree.getroot()

        tipo_elem = root.find("type")
        if tipo_elem is not None and tipo_elem.text:
            tipo = tipo_elem.text.strip().lower()
            if tipo != "turing":
                raise ValueError(
                    f"El archivo .jff es de tipo '{tipo}', no una Máquina de Turing de una cinta ('turing')."
                )

        # JFLAP puede guardar estados dentro de <automaton> o <structure> directamente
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

            # En JFLAP, <read/> o <write/> vacío representa el símbolo blanco (□)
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
        # Si todos los símbolos no blancos son mayúsculas o símbolos especiales (ej. 0, 1, A, B),
        # tomamos por defecto los no blancos que no sean marcadores auxiliares o todos los != blanco.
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

    # -------------------------------------------------------------------------
    # Exportación a texto de definición formal
    # -------------------------------------------------------------------------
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


EJEMPLOS_MT = {
    "anbn": ("Lenguaje aⁿbⁿ (n ≥ 1)", _ejemplo_anbn),
    "comp_bin": ("Complemento binario (0 ↔ 1)", _ejemplo_complemento_binario),
}