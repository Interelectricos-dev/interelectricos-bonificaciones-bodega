import json
from typing import Any, Dict, List, Optional, Tuple

from src.config import get_logger

logger = get_logger("dispatch_parser")


class DispatchParser:
    """Capa de ingesta, lectura y estructuración de datos de entrada."""

    @staticmethod
    def parse_webhook_payload(body: Dict[str, Any]) -> Tuple[Optional[str], Optional[str], Optional[str], Optional[str]]:
        """
        Extrae datos limpios de un payload de webhook (Green API):
        Retorna (chat_id, texto, download_url_audio, id_mensaje).
        """
        tipo_webhook = body.get("typeWebhook")
        if tipo_webhook not in ("incomingMessageReceived", "outgoingMessageReceived"):
            return None, None, None, None

        sender_data = body.get("senderData", {})
        chat_id = sender_data.get("chatId")
        msg_data = body.get("messageData", {})
        msg_type = msg_data.get("typeMessage")
        msg_id = body.get("idMessage")

        if msg_type == "textMessage":
            texto = msg_data.get("textMessageData", {}).get("textMessage")
            return chat_id, texto, None, msg_id

        if msg_type == "extendedTextMessage":
            texto = msg_data.get("extendedTextMessageData", {}).get("text")
            return chat_id, texto, None, msg_id

        if msg_type in ("audioMessage", "voiceMessage"):
            download_url = msg_data.get("fileMessageData", {}).get("downloadUrl")
            return chat_id, None, download_url, msg_id

        return chat_id, None, None, msg_id

    @staticmethod
    def _extraer_items_despacho(nodo: Any) -> Tuple[List[Dict[str, Any]], bool]:
        """
        Desenvuelve recursivamente cualquier estructura JSON devuelta por la IA.
        Soporta:
          - Objeto envoltorio estándar: {"es_despacho": true, "despachos": [...]}
          - Arreglo envolviendo uno o más objetos envoltorio: [{"es_despacho": true, "despachos": [...]}]
          - Arreglo directo de despachos: [{"tipo_factura": "IC", ...}, ...]
          - Despacho único plano: {"tipo_factura": "IC", ...}
        Retorna (lista_despachos, es_explicitamente_no_despacho).
        """
        if isinstance(nodo, dict):
            if nodo.get("es_despacho") is False and not nodo.get("despachos"):
                return [], True
            if "despachos" in nodo and isinstance(nodo["despachos"], list):
                items: List[Dict[str, Any]] = []
                for sub in nodo["despachos"]:
                    sub_items, _ = DispatchParser._extraer_items_despacho(sub)
                    items.extend(sub_items)
                return items, False
            if "es_despacho" in nodo and len(nodo) == 1:
                return [], not bool(nodo["es_despacho"])
            return [nodo], False

        if isinstance(nodo, list):
            items_totales: List[Dict[str, Any]] = []
            todos_no_despacho = bool(nodo)
            for elemento in nodo:
                sub_items, es_no = DispatchParser._extraer_items_despacho(elemento)
                items_totales.extend(sub_items)
                if not es_no:
                    todos_no_despacho = False
            return items_totales, todos_no_despacho

        raise ValueError("Formato de respuesta inesperado del extractor de datos.")

    @staticmethod
    def parse_ai_json_response(raw_text: str) -> List[Dict[str, Any]]:
        """
        Parsea el texto JSON devuelto por el modelo multimodal y extrae la lista de despachos.
        Lanza ValueError si el mensaje no corresponde a un despacho o si el JSON es inválido.
        """
        texto_limpio = raw_text.strip()
        if texto_limpio.startswith("```"):
            lineas = texto_limpio.splitlines()
            if lineas and lineas[0].startswith("```"):
                lineas = lineas[1:]
            if lineas and lineas[-1].strip() == "```":
                lineas = lineas[:-1]
            texto_limpio = "\n".join(lineas).strip()

        try:
            data = json.loads(texto_limpio)
        except json.JSONDecodeError as exc:
            logger.error("Error al decodificar JSON de IA: %s | Contenido: %s", exc, raw_text)
            raise ValueError(f"Respuesta de IA con formato JSON inválido: {exc}")

        despachos, es_no_despacho = DispatchParser._extraer_items_despacho(data)

        if es_no_despacho:
            raise ValueError("NO_ES_DESPACHO: El mensaje no describe despachos de bodega.")

        if not despachos:
            raise ValueError("NO_ES_DESPACHO: No se detectaron despachos en el mensaje.")

        return despachos

