import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from src.config import get_logger, settings

logger = get_logger("dispatch_exporter")


class DispatchExporter:
    """Capa de formateo, presentación y generación de artefactos y reportes finales."""

    @staticmethod
    def describir_incompleto(inc: Dict[str, Any]) -> str:
        """Construye una descripción legible y pedagógica de un despacho con datos omitidos."""
        tipo = inc.get("tipo_factura")
        num = inc.get("numero_factura")
        emp = inc.get("nombre_empleado")
        motivo = inc.get("motivo", "Datos incompletos")

        if tipo and num and not emp:
            return f"Factura *{tipo}-{num}*: falta el nombre del auxiliar"
        if emp and (not num or not tipo):
            return f"Auxiliar *{emp}*: falta el número o serie de factura"
        if tipo and num and emp:
            return f"Factura *{tipo}-{num}* ({emp}): {motivo}"
        return f"Despacho #{inc.get('indice', '?')}: {motivo}"

    @staticmethod
    def _formatear_fecha_hora(fecha_hora_str: str) -> str:
        """Formatea fecha y hora omitiendo segundos: YYYY-MM-DD HH:MM."""
        s = str(fecha_hora_str).strip()
        partes = s.split()
        if len(partes) >= 2:
            return f"{partes[0]} {partes[1][:5]}"
        return s[:16]

    @classmethod
    def formatear_mensaje_whatsapp(
        cls,
        nuevos: List[Dict[str, Any]],
        duplicados: Optional[List[Dict[str, Any]]] = None,
        incompletos: Optional[List[Dict[str, Any]]] = None,
    ) -> str:
        """
        Genera el mensaje final de confirmación estructurado con formato enriquecido para WhatsApp.
        """
        duplicados = duplicados or []
        incompletos = incompletos or []
        lineas: List[str] = []

        # Caso 1: Cero registros nuevos guardados
        if not nuevos:
            if duplicados and not incompletos:
                lineas.append("⚠ *AVISO DE DUPLICIDAD*")
                lineas.append("Las siguientes facturas ya estaban registradas:")
                for d in duplicados:
                    lineas.append(f"• *{d['nombre_oficial']}*: {d['factura_label']}")
                return "\n".join(lineas)

            if incompletos and not duplicados:
                lineas.append("⚠ *DATOS INCOMPLETOS*")
                lineas.append("No se pudo registrar por datos faltantes:")
                for inc in incompletos:
                    lineas.append(f"• {cls.describir_incompleto(inc)}")
                lineas.append("\nReenvío requerido:")
                lineas.append("`IC104958 Edward 3 puntos`")
                return "\n".join(lineas)

            if incompletos and duplicados:
                lineas.append("⚠ *NINGÚN DESPACHO REGISTRADO*")
                lineas.append("\n*Duplicados:*")
                for d in duplicados:
                    lineas.append(f"• *{d['nombre_oficial']}*: {d['factura_label']}")
                lineas.append("\n*Incompletos:*")
                for inc in incompletos:
                    lineas.append(f"• {cls.describir_incompleto(inc)}")
                lineas.append("\nPor favor reenvía únicamente los incompletos.")
                return "\n".join(lineas)

            return "⚠ *No se procesaron despachos en este mensaje.*"

        # Caso 2: Exactamente 1 despacho nuevo
        if len(nuevos) == 1:
            r = nuevos[0]
            fecha_hora_txt = cls._formatear_fecha_hora(r.get("fecha_hora", ""))
            lineas.append(
                "✓ *DESPACHO REGISTRADO*\n"
                f"• *Factura:* {r['factura_label']}\n"
                f"• *Auxiliar:* {r['nombre_oficial']} (ID: {r['id_empleado']})\n"
                f"• *Puntos:* {r['puntos_esfuerzo']} pts | {r['puntos_error']} err\n"
                f"• *Hora:* {fecha_hora_txt}"
            )
        # Caso 3: Múltiples despachos nuevos en bloque
        else:
            fecha_hora_txt = cls._formatear_fecha_hora(nuevos[0].get("fecha_hora", ""))
            lineas.append(f"✓ *{len(nuevos)} DESPACHOS REGISTRADOS*")
            for idx, r in enumerate(nuevos, start=1):
                lineas.append(
                    f"{idx}. *{r['factura_label']}* — {r['nombre_oficial']} "
                    f"({r['puntos_esfuerzo']} pts | {r['puntos_error']} err)"
                )
            lineas.append(f"• *Hora:* {fecha_hora_txt}")

        # Avisos adicionales en lotes mixtos
        if duplicados:
            lineas.append("\n⚠ *Duplicados (ya registrados):*")
            for d in duplicados:
                lineas.append(f"• *{d['nombre_oficial']}*: {d['factura_label']}")

        if incompletos:
            lineas.append("\n⚠ *Incompletos (requieren reenvío):*")
            for inc in incompletos:
                lineas.append(f"• {cls.describir_incompleto(inc)}")
            lineas.append(
                f"\nLos {len(nuevos)} despachos válidos ya quedaron guardados."
            )

        return "\n".join(lineas)

    @staticmethod
    def formatear_error_operativo(mensaje_error: str) -> str:
        """
        Formatea un mensaje de error operacional para WhatsApp en lenguaje 100% humano y operativo,
        sin tecnicismos de programación, guiando a Luis sobre qué hacer para solucionarlo.
        """
        msg_lower = mensaje_error.lower()

        if "503" in msg_lower or "service unavailable" in msg_lower or "high demand" in msg_lower:
            return (
                "⚠ *CONGESTIÓN TEMPORAL EN EL SERVICIO DE VOZ*\n\n"
                "El servicio de reconocimiento de voz está presentando alta demanda en este momento (no fue un error de tu audio).\n\n"
                "👉 *¿Cómo solucionarlo?*\n"
                "Espera *1 minuto* y vuelve a reenviar el mismo audio tal como está."
            )

        if "timed out" in msg_lower or "timeout" in msg_lower or "gemini" in msg_lower:
            return (
                "⚠ *AUDIO MUY LARGO O CONGESTIÓN TEMPORAL*\n\n"
                "El audio contenía demasiadas facturas juntas o hubo demora en el servicio y se agotó el tiempo máximo de procesamiento.\n\n"
                "👉 *¿Cómo solucionarlo?*\n"
                "Por favor reenvía este lote dividiéndolo en *2 notas de voz más cortas* (de unos 30 a 45 segundos cada una).\n\n"
                "💡 *Ejemplo al dictar:*\n"
                "• Audio 1: `Para Edward: IC 104958 3 puntos, DP 36600 2 puntos...`\n"
                "• Audio 2: `Para Sneider: IC 105193 3 puntos...`"
            )

        if "sheets" in msg_lower or "google" in msg_lower or "500" in msg_lower:
            return (
                "⚠ *PAUSA TEMPORAL EN GOOGLE SHEETS*\n\n"
                "Hubo un pestañeo de conexión al intentar guardar en la hoja de cálculo.\n\n"
                "👉 *¿Cómo solucionarlo?*\n"
                "Espera 1 minuto y vuelve a enviar el audio o mensaje para que quede registrado."
            )

        return (
            "⚠ *NO SE PUDO REGISTRAR EL DESPACHO*\n\n"
            "El sistema no logró procesar los datos de este mensaje.\n\n"
            "👉 *¿Cómo solucionarlo?*\n"
            "Verifica que el audio se escuche claro o envía los despachos en texto con este formato:\n\n"
            "• Individual: `IC104958 Edward 3 puntos`\n"
            "• En bloque: `Para Edward: IC 104958 3 puntos, DP 36600 2 puntos`"
        )

    @staticmethod
    def exportar_reporte_auditoria_json(
        datos_procesados: Dict[str, Any], prefijo: str = "lote_despachos"
    ) -> Optional[Path]:
        """Exporta un artefacto JSON en reports/ (o /tmp en Vercel) para trazabilidad y auditoría."""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        directorio = Path("/tmp") if os.getenv("VERCEL") else settings.REPORTS_DIR
        archivo_salida = directorio / f"{prefijo}_{timestamp}.json"
        try:
            with open(archivo_salida, "w", encoding="utf-8") as f:
                json.dump(datos_procesados, f, indent=2, ensure_ascii=False)
            logger.info("Reporte de auditoría generado en: %s", archivo_salida)
            return archivo_salida
        except Exception as exc:
            logger.debug("No se persistió reporte JSON en entorno serverless: %s", exc)
            return None

