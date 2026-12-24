from email.message import EmailMessage

import aiosmtplib

from app.core.config import Settings, get_settings


async def send_otp_email(
    recipient_email: str,
    recipient_name: str,
    otp_code: str,
    settings: Settings | None = None,
) -> None:
    """Envia o codigo temporario de 6 digitos por SMTP institucional ou Mailpit."""
    cfg = settings or get_settings()

    message = EmailMessage()
    message["From"] = f"{cfg.SMTP_FROM_NAME} <{cfg.SMTP_FROM_EMAIL}>"
    message["To"] = recipient_email
    message["Subject"] = f"Seu código de acesso ao OSCE FAMED-UFPA: {otp_code}"

    plain_body = (
        f"Olá, {recipient_name}.\n\n"
        f"Seu código temporário de acesso à Plataforma OSCE FAMED-UFPA é: {otp_code}\n\n"
        f"Este código expira em {cfg.OTP_EXPIRE_MINUTES} minutos e é de uso único.\n"
        f"Se você não solicitou este acesso, ignore este e-mail.\n"
    )

    html_body = f"""
    <div style="font-family: Arial, sans-serif; max-width: 520px; margin: 0 auto; padding: 24px; border: 1px solid #e2e8f0; border-radius: 12px; color: #0f172a;">
      <h2 style="margin: 0 0 8px; color: #0f172a;">Plataforma OSCE — FAMED/UFPA</h2>
      <p style="margin: 0 0 16px; color: #475569;">Olá, <strong>{recipient_name}</strong>.</p>
      <p style="margin: 0 0 12px;">Use o código temporário abaixo para entrar na plataforma:</p>
      <div style="background: #f1f5f9; border-radius: 8px; padding: 16px; text-align: center; margin: 16px 0;">
        <span style="font-size: 32px; font-weight: 700; letter-spacing: 8px; color: #0f766e;">{otp_code}</span>
      </div>
      <p style="margin: 0; font-size: 13px; color: #64748b;">
        Válido por {cfg.OTP_EXPIRE_MINUTES} minutos. Se você não solicitou este acesso, ignore esta mensagem.
      </p>
    </div>
    """

    message.set_content(plain_body)
    message.add_alternative(html_body, subtype="html")

    smtp_kwargs: dict = {
        "hostname": cfg.SMTP_HOST,
        "port": cfg.SMTP_PORT,
        "use_tls": False,
        "start_tls": cfg.SMTP_USE_TLS,
    }
    if cfg.SMTP_USER:
        smtp_kwargs["username"] = cfg.SMTP_USER
        smtp_kwargs["password"] = cfg.SMTP_PASSWORD

    await aiosmtplib.send(message, **smtp_kwargs)


async def send_results_published_email(
    recipient_email: str,
    recipient_name: str,
    exam_title: str,
    discipline: str,
    academic_term: str,
    settings: Settings | None = None,
) -> None:
    """Notifica o estudante quando os resultados e feedbacks do OSCE sao liberados."""
    cfg = settings or get_settings()

    message = EmailMessage()
    message["From"] = f"{cfg.SMTP_FROM_NAME} <{cfg.SMTP_FROM_EMAIL}>"
    message["To"] = recipient_email
    message["Subject"] = f"Resultados liberados: {exam_title} ({discipline})"

    plain_body = (
        f"Olá, {recipient_name}.\n\n"
        f"Os resultados e feedbacks formativos da avaliação {exam_title} "
        f"({discipline} — {academic_term}) já estão disponíveis na Plataforma OSCE FAMED-UFPA.\n\n"
        f"Acesse a plataforma usando seu e-mail institucional para consultar sua nota final, "
        f"o espelho dos checklists e as observações dos avaliadores.\n"
    )

    html_body = f"""
    <div style="font-family: Arial, sans-serif; max-width: 540px; margin: 0 auto; padding: 24px; border: 1px solid #e2e8f0; border-radius: 12px; color: #0f172a;">
      <h2 style="margin: 0 0 8px; color: #0f766e;">Resultados Liberados — OSCE FAMED/UFPA</h2>
      <p style="margin: 0 0 14px; color: #475569;">Olá, <strong>{recipient_name}</strong>.</p>
      <p style="margin: 0 0 12px;">
        Os resultados da avaliação <strong>{exam_title}</strong> ({discipline} — {academic_term})
        acabam de ser publicados pela coordenação.
      </p>
      <div style="background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 8px; padding: 14px; margin: 16px 0; font-size: 14px; color: #334155;">
        Entre na plataforma com seu e-mail institucional para visualizar sua nota final, o desempenho
        por estação, o espelho detalhado de cada checklist e as observações formativas.
      </div>
    </div>
    """

    message.set_content(plain_body)
    message.add_alternative(html_body, subtype="html")

    smtp_kwargs: dict = {
        "hostname": cfg.SMTP_HOST,
        "port": cfg.SMTP_PORT,
        "use_tls": False,
        "start_tls": cfg.SMTP_USE_TLS,
    }
    if cfg.SMTP_USER:
        smtp_kwargs["username"] = cfg.SMTP_USER
        smtp_kwargs["password"] = cfg.SMTP_PASSWORD

    await aiosmtplib.send(message, **smtp_kwargs)
