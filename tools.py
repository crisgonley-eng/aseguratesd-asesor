# tools.py
import os

import requests

import db


def _notificar_whatsapp(nombre: str, telefono: str, ramo: str, detalles: str) -> dict:
    """Envía la notificación del lead al WhatsApp del asesor (si hay credenciales).

    No revienta si faltan credenciales: solo devuelve un estado informativo.
    """
    token = os.getenv("WHATSAPP_TOKEN", "").strip()
    phone_number_id = os.getenv("WHATSAPP_PHONE_NUMBER_ID", "").strip()
    to = os.getenv("WHATSAPP_TO", "573043501762").strip()
    version = os.getenv("WHATSAPP_API_VERSION", "v25.0").strip()
    template = os.getenv("WHATSAPP_TEMPLATE_NAME", "nuevo_lead_notificacion").strip()
    lang = os.getenv("WHATSAPP_TEMPLATE_LANG", "es").strip()

    if not token or not phone_number_id:
        return {"enviado": False, "motivo": "sin_credenciales"}

    # El número de prueba de Meta solo entrega MENSAJES TIPO PLANTILLA (template),
    # no texto libre. Por eso se usa una plantilla.
    url = f"https://graph.facebook.com/{version}/{phone_number_id}/messages"
    payload = {
        "messaging_product": "whatsapp",
        "to": to,
        "type": "template",
        "template": {
            "name": template,
            "language": {"code": lang},
            "components": [
                {
                    "type": "body",
                    "parameters": [
                        {"type": "text", "parameter_name": "nombre", "text": nombre},
                        {"type": "text", "parameter_name": "ramo", "text": ramo},
                        {"type": "text", "parameter_name": "telefono", "text": telefono},
                    ],
                }
            ],
        },
    }
    try:
        resp = requests.post(
            url,
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
            },
            json=payload,
            timeout=15,
        )
        ok = resp.status_code == 200
        if not ok:
            print(f"[WhatsApp] error {resp.status_code}: {resp.text[:300]}")
        return {"enviado": ok, "status_http": resp.status_code}
    except Exception as exc:  # pragma: no cover - fallos de red
        print(f"[WhatsApp] excepción: {exc}")
        return {"enviado": False, "error": str(exc)}


def _notificar_email(nombre: str, telefono: str, ramo: str, detalles: str) -> dict:
    """Envía la notificación del lead al correo del asesor vía Resend (HTTPS).

    Usa la API de Resend (HTTPS), que sí funciona en el plan gratis de Render
    (el SMTP directo está bloqueado en el plan free).
    """
    api_key = os.getenv("RESEND_API_KEY", "").strip()
    to = os.getenv("SMTP_TO", "crisgonley@gmail.com").strip()

    if not api_key:
        return {"enviado": False, "motivo": "sin_api_key_resend"}

    asunto = f"🔔 Nuevo lead de Asegúrate SD: {nombre} - {ramo}"
    cuerpo = (
        f"Nuevo lead registrado por Sofía:\n\n"
        f"👤 Nombre: {nombre}\n"
        f"📱 Teléfono: {telefono}\n"
        f"🛡️ Ramo: {ramo}\n"
        f"📝 Detalles: {detalles}\n\n"
        f"Revísalo en el panel: https://aseguratesd-asesor.onrender.com/admin\n"
    )

    try:
        resp = requests.post(
            "https://api.resend.com/emails",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json={
                "from": "Asegúrate SD <onboarding@resend.dev>",
                "to": [to],
                "subject": asunto,
                "text": cuerpo,
            },
            timeout=20,
        )
        ok = resp.status_code in (200, 201, 202)
        if not ok:
            print(f"[Email] error {resp.status_code}: {resp.text[:300]}")
        return {"enviado": ok, "status_http": resp.status_code}
    except Exception as exc:  # pragma: no cover - fallos de red
        print(f"[Email] excepción: {exc}")
        return {"enviado": False, "error": str(exc)}


def registrar_lead_cotizacion(
    nombre_completo: str,
    telefono_whatsapp: str,
    ramo_interes: str,
    detalles_perfilamiento: str,
    correo_electronico: str = "",
) -> dict:
    """Registra un prospecto calificado para cotización en el CRM.

    Args:
        nombre_completo: Nombre completo del prospecto.
        telefono_whatsapp: Número de WhatsApp en formato internacional.
        ramo_interes: Ramo o tipo de seguro que le interesa.
        detalles_perfilamiento: Detalles del perfilamiento (tipo de
            establecimiento, tamaño, etc.).
        correo_electronico: Correo electrónico (opcional).

    Returns:
        dict con status y mensaje de confirmación.
    """
    origen = "Asesor Virtual Gemini - Asegúrate SD"

    # 1) Persistir el lead.
    lead_id = db.insertar_lead(
        nombre=nombre_completo,
        telefono=telefono_whatsapp,
        correo=correo_electronico,
        ramo=ramo_interes,
        detalles=detalles_perfilamiento,
        origen=origen,
    )
    print(
        f"[CRM LEAD REGISTRADO #{lead_id}]: "
        f"{nombre_completo} | {telefono_whatsapp} | {ramo_interes}"
    )

    # 2) Notificar al asesor por email (canal único, sin token, no expira).
    notif_email = _notificar_email(
        nombre_completo, telefono_whatsapp, ramo_interes, detalles_perfilamiento
    )

    return {
        "status": "success",
        "mensaje": "Lead registrado correctamente. Un asesor contactará al cliente.",
        "lead_id": lead_id,
        "email_notificado": notif_email.get("enviado", False),
    }


def derivar_a_asesor_humano(motivo: str, resumen_caso: str) -> dict:
    """Transfiere la conversación a un asesor humano de Asegúrate SD.

    Args:
        motivo: Motivo de la derivación (p. ej. siniestro urgente o solicitud).
        resumen_caso: Resumen del caso hasta el momento.

    Returns:
        dict con status y mensaje de confirmación del handoff.
    """
    print(f"[HANDOFF HUMANO ACTIVADO]: Motivo: {motivo} | Resumen: {resumen_caso}")
    return {
        "status": "handoff_ready",
        "mensaje": "Conversación transferida a la cola humana de Asegúrate SD.",
    }
