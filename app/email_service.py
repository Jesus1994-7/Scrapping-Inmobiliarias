"""
Servicio de alertas por correo electrónico (Gmail SMTP).
"""
import logging
import os
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import List

logger = logging.getLogger(__name__)

SMTP_HOST = os.getenv("SMTP_HOST", "smtp.gmail.com")
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
SMTP_USER = os.getenv("SMTP_USER", "")
SMTP_PASS = os.getenv("SMTP_PASS", "")
ALERT_TO = os.getenv("ALERT_TO", "")


def _build_html(new_props: List[dict], changed_props: List[dict]) -> str:
    rows_new = ""
    for p in new_props:
        price_str = f"{p['price']:,.0f} €".replace(",", ".") if p.get("price") else "N/D"
        img = f'<img src="{p["image_url"]}" style="max-height:80px;border-radius:4px">' if p.get("image_url") else ""
        rows_new += f"""
        <tr>
          <td style="padding:8px">{img}</td>
          <td style="padding:8px"><a href="{p['url']}" style="color:#1d4ed8">{p.get('title','Sin título')}</a></td>
          <td style="padding:8px">{p.get('address','—')}</td>
          <td style="padding:8px;font-weight:bold;color:#16a34a">{price_str}</td>
          <td style="padding:8px">{p.get('source','')}</td>
        </tr>"""

    rows_changed = ""
    for p in changed_props:
        new_price = f"{p['price']:,.0f} €".replace(",", ".") if p.get("price") else "N/D"
        old_price = f"{p['old_price']:,.0f} €".replace(",", ".") if p.get("old_price") else "N/D"
        diff = p.get("price", 0) - p.get("old_price", 0)
        color = "#dc2626" if diff > 0 else "#16a34a"
        arrow = "▲" if diff > 0 else "▼"
        rows_changed += f"""
        <tr>
          <td style="padding:8px"><a href="{p['url']}" style="color:#1d4ed8">{p.get('title','Sin título')}</a></td>
          <td style="padding:8px">{p.get('address','—')}</td>
          <td style="padding:8px;text-decoration:line-through;color:#6b7280">{old_price}</td>
          <td style="padding:8px;font-weight:bold;color:{color}">{arrow} {new_price}</td>
          <td style="padding:8px">{p.get('source','')}</td>
        </tr>"""

    section_new = ""
    if new_props:
        section_new = f"""
        <h2 style="color:#1d4ed8">🏠 Nuevas propiedades ({len(new_props)})</h2>
        <table style="width:100%;border-collapse:collapse;font-size:14px">
          <thead><tr style="background:#f3f4f6">
            <th style="padding:8px"></th>
            <th style="padding:8px;text-align:left">Título</th>
            <th style="padding:8px;text-align:left">Dirección</th>
            <th style="padding:8px;text-align:left">Precio</th>
            <th style="padding:8px;text-align:left">Fuente</th>
          </tr></thead>
          <tbody>{rows_new}</tbody>
        </table>"""

    section_changed = ""
    if changed_props:
        section_changed = f"""
        <h2 style="color:#b45309">💰 Cambios de precio ({len(changed_props)})</h2>
        <table style="width:100%;border-collapse:collapse;font-size:14px">
          <thead><tr style="background:#f3f4f6">
            <th style="padding:8px;text-align:left">Título</th>
            <th style="padding:8px;text-align:left">Dirección</th>
            <th style="padding:8px;text-align:left">Precio anterior</th>
            <th style="padding:8px;text-align:left">Precio nuevo</th>
            <th style="padding:8px;text-align:left">Fuente</th>
          </tr></thead>
          <tbody>{rows_changed}</tbody>
        </table>"""

    return f"""
    <html><body style="font-family:Arial,sans-serif;max-width:900px;margin:auto;padding:20px">
      <h1 style="color:#111827">📊 Alerta Inmobiliaria — Elda</h1>
      {section_new}
      {section_changed}
      <p style="color:#6b7280;font-size:12px;margin-top:32px">
        Enviado automáticamente por Real Estate Tracker.
      </p>
    </body></html>"""


def send_alert(new_props: List[dict], changed_props: List[dict]) -> bool:
    """Envía email con propiedades nuevas y cambios de precio. Devuelve True si OK."""
    if not new_props and not changed_props:
        return True
    if not all([SMTP_USER, SMTP_PASS, ALERT_TO]):
        logger.warning("Email no configurado (SMTP_USER/SMTP_PASS/ALERT_TO vacíos). Salteando alerta.")
        return False

    total = len(new_props) + len(changed_props)
    subject = f"[Inmobiliaria] {total} actualizaciones — {len(new_props)} nuevas, {len(changed_props)} cambios"

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = SMTP_USER
    msg["To"] = ALERT_TO

    html_body = _build_html(new_props, changed_props)
    msg.attach(MIMEText(html_body, "html"))

    try:
        with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=15) as server:
            server.ehlo()
            server.starttls()
            server.login(SMTP_USER, SMTP_PASS)
            server.sendmail(SMTP_USER, ALERT_TO, msg.as_string())
        logger.info("Email de alerta enviado a %s (%d actualizaciones).", ALERT_TO, total)
        return True
    except Exception as exc:
        logger.error("Error enviando email: %s", exc)
        return False
