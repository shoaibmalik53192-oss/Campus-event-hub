from email.message import EmailMessage
from io import BytesIO
import smtplib
import ssl
import qrcode
import streamlit as st


def _get_smtp_config() -> tuple[str, str]:
    """Read SMTP email and app password from Streamlit secrets."""
    smtp_email = str(st.secrets.get("SMTP_EMAIL", "")).strip()
    raw_password = str(st.secrets.get("SMTP_APP_PASSWORD", ""))
    # App passwords sometimes have spaces when copied; strip whitespace cleanly
    smtp_password = "".join(raw_password.split())
    return smtp_email, smtp_password


def generate_qr_png(data: str) -> bytes:
    """Generate a clean, high-contrast PNG QR code with a proper white border."""
    clean_data = str(data).strip()
    if not clean_data:
        raise ValueError("QR data cannot be empty.")

    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=12,
        border=4,
    )
    qr.add_data(clean_data)
    qr.make(fit=True)

    img = qr.make_image(fill_color="black", back_color="white")
    buffer = BytesIO()
    img.save(buffer, format="PNG")
    return buffer.getvalue()


def send_qr_email(
    to_email: str,
    attendee_name: str,
    event_title: str,
    ticket_id: str,
    qr_data: str,
) -> tuple[bool, str]:
    """Send an event entry pass email with an attached QR code PNG."""
    smtp_email, smtp_password = _get_smtp_config()
    if not smtp_email or not smtp_password:
        return False, "SMTP_EMAIL or SMTP_APP_PASSWORD is missing in .streamlit/secrets.toml"

    recipient = str(to_email).strip()
    if not recipient:
        return False, "Recipient email address is empty."

    try:
        qr_bytes = generate_qr_png(qr_data)
    except Exception as exc:
        return False, f"Failed to generate QR code: {exc}"

    msg = EmailMessage()
    msg["Subject"] = f"Your Entry Pass - {event_title} ({ticket_id})"
    msg["From"] = smtp_email
    msg["To"] = recipient
    msg.set_content(
        f"Hello {attendee_name},\n\n"
        f"Your registration for '{event_title}' is confirmed.\n"
        f"Ticket ID: {ticket_id}\n\n"
        f"Your QR code pass is attached as a PNG file. Please show it at entry.\n\n"
        f"Regards,\nEventiz"
    )
    msg.add_attachment(
        qr_bytes,
        maintype="image",
        subtype="png",
        filename=f"{ticket_id}_qr.png",
    )

    context = ssl.create_default_context()
    last_error: Exception | None = None

    # Attempt 1: SMTP_SSL on port 465
    try:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=15, context=context) as server:
            server.login(smtp_email, smtp_password)
            server.send_message(msg)
        return True, "QR code sent to your email successfully."
    except Exception as exc:
        last_error = exc

    # Attempt 2: SMTP + STARTTLS on port 587
    try:
        with smtplib.SMTP("smtp.gmail.com", 587, timeout=15) as server:
            server.ehlo()
            server.starttls(context=context)
            server.ehlo()
            server.login(smtp_email, smtp_password)
            server.send_message(msg)
        return True, "QR code sent to your email successfully."
    except Exception as exc:
        last_error = exc

    err_name = type(last_error)._name_ if last_error else "Error"
    return False, f"Failed to send email ({err_name}): {last_error}"