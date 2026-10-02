"""认证邮件发送。"""

from __future__ import annotations

import logging
import smtplib
from email.message import EmailMessage

from .config import settings

logger = logging.getLogger(__name__)


def send_auth_email(*, recipient: str, subject: str, text: str) -> None:
    """发送认证邮件；本地 mock 模式只记录日志，不连接外部邮件服务。"""
    mode = (settings.auth_email_mode or "smtp").strip().lower()
    if mode in {"mock", "simulated"}:
        if settings.public_deploy:
            raise RuntimeError("公网部署禁止使用模拟邮箱模式")
        logger.info("模拟邮箱收件人=%s 主题=%s 内容=%s", recipient, subject, text.replace("\n", " "))
        return
    if mode != "smtp":
        raise RuntimeError("AUTH_EMAIL_MODE 只支持 smtp 或 mock")
    if not settings.smtp_host:
        raise RuntimeError("尚未配置 SMTP，无法发送邮件；请先设置 SMTP_HOST")

    message = EmailMessage()
    message["From"] = settings.email_from
    message["To"] = recipient
    message["Subject"] = subject
    message.set_content(text)

    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as server:
        if settings.smtp_starttls:
            server.starttls()
        if settings.smtp_username:
            server.login(settings.smtp_username, settings.smtp_password or "")
        server.send_message(message)

    logger.info("认证邮件已发送 recipient=%s subject=%s", recipient, subject)
