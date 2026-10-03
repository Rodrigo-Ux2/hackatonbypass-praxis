"""Fachada del módulo para plataforma y agentes: detectar, proponer, volver, editar y ejecutar en borrador."""

from __future__ import annotations

from datetime import date

from contratos.alerta import Alerta
from contratos.consulta import ConsultaRegistrada
from contratos.paquete import Alternativa, DecisionPackage
from precios import acciones, chat, detectores, ejecutor, grafo
from precios.consultas import Registro
from precios.fuente import Fuente, fuente_por_defecto

PARAMETROS_DE_ESTRATEGIA = ("alza_maxima_pct", "margen_objetivo_pct")


class ModuloPrecios:
    def __init__(self, fuente: Fuente | None = None):
        self.reg = Registro(fuente or fuente_por_defecto())

    @property
    def consultas(self) -> dict[str, ConsultaRegistrada]:
        return self.reg.consultas

    def detectar(self, corte: date) -> list[Alerta]:
        """Vigía del dominio al día simulado."""
        return detectores.detectar(self.reg, corte)

    def proponer(self, alerta: Alerta, textos_externos: dict[str, str] | None = None) -> grafo.Resultado:
        """Evidencia → Analista → Verificador → Estrategia. La alerta queda lista para `propuesta`."""
        return grafo.procesar(self.reg, alerta, textos_externos=textos_externos)

    def regenerar(self, alerta: Alerta, paquete: DecisionPackage, **restricciones) -> grafo.Resultado:
        """"Volver al paso anterior": nueva versión del paquete con otras condiciones (alza máxima, margen objetivo)."""
        return grafo.regenerar(self.reg, alerta, paquete, restricciones)

    def editar(self, alerta: Alerta, paquete: DecisionPackage, accion_id: str,
               parametros: dict) -> tuple[Alternativa | None, list[str]]:
        """Decisión "editar": aplica los parámetros del humano a la alternativa y pasa los guardrails."""
        base = next((a for a in paquete.alternativas if a.accion_id == accion_id), None)
        if base is None:
            return None, [f"La acción {accion_id} no está entre las alternativas"]
        if any(k in parametros for k in PARAMETROS_DE_ESTRATEGIA):
            nuevo = self.regenerar(alerta, paquete, **{k: parametros[k] for k in PARAMETROS_DE_ESTRATEGIA if k in parametros})
            base = next((a for a in nuevo.paquete.alternativas if a.accion_id == accion_id), base)
        editada = base.model_copy(deep=True)
        if "precios" in parametros:
            por_sku = {p["sku"]: p for p in parametros["precios"]}
            editada.parametros["precios"] = [{**p, **por_sku.get(p["sku"], {})} for p in base.parametros.get("precios", [])]
        topes = {r["segmento"]: r["tope_descuento_pct"] for r in
                 self.reg.ejecutar("topes_y_margenes", alerta.fecha_simulada).filas}
        errores = acciones.validar_parametros(accion_id, editada.parametros, base, topes)
        return (None if errores else editada), errores

    def efectos(self, alerta: Alerta, alternativa: Alternativa) -> list[dict]:
        return ejecutor.efectos(alerta, alternativa)

    def sigue_activa(self, alerta: Alerta, corte: date) -> bool:
        return ejecutor.sigue_activa(self.reg, alerta, corte)

    def preguntar_margen(self, texto: str, corte: date) -> dict:
        return chat.preguntar_margen(self.reg, texto, corte)
