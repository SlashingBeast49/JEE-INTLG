from __future__ import annotations

import logging
import smtplib
from dataclasses import dataclass
from email.message import EmailMessage
from typing import Optional

import httpx

from app.core.config import get_settings

logger = logging.getLogger("jee_intelligence.email")


@dataclass
class OutgoingEmail:
    to_email: str
    subject: str
    html_body: str
    text_body: str
    email_type: str


class EmailService:
    """Provider-agnostic transactional email service (console | smtp | resend).

    SECURITY: Never logs password reset or email verification tokens.
    """

    def __init__(self) -> None:
        self.settings = get_settings()
        # In-memory test/dev capture buffer storing redacted metadata by default;
        # automated tests can inspect URLs explicitly via a dedicated hook without polluting logs.
        self._test_outbox: list[dict[str, str]] = []
        self._capture_for_tests: bool = False

    def enable_test_capture(self, enabled: bool = True) -> None:
        self._capture_for_tests = enabled
        if enabled:
            self._test_outbox.clear()

    def get_test_outbox(self) -> list[dict[str, str]]:
        return list(self._test_outbox)

    def _send(self, msg: OutgoingEmail, action_url: Optional[str] = None) -> bool:
        if self._capture_for_tests:
            self._test_outbox.append(
                {
                    "to_email": msg.to_email,
                    "subject": msg.subject,
                    "email_type": msg.email_type,
                    "action_url": action_url or "",
                }
            )

        provider = self.settings.email_provider.lower()
        if provider == "console":
            # Never log raw tokens or full URLs containing tokens.
            logger.info(
                "email_queued provider=console type=%s recipient=%s subject=%s",
                msg.email_type,
                msg.to_email,
                msg.subject,
            )
            return True

        if provider == "resend":
            return self._send_via_resend(msg)

        if provider == "smtp":
            return self._send_via_smtp(msg)

        logger.warning("email_unknown_provider provider=%s", provider)
        return False

    def _send_via_resend(self, msg: OutgoingEmail) -> bool:
        if not self.settings.resend_api_key:
            logger.error("resend_api_key_missing type=%s", msg.email_type)
            return False
        try:
            response = httpx.post(
                "https://api.resend.com/emails",
                headers={
                    "Authorization": f"Bearer {self.settings.resend_api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "from": self.settings.email_from,
                    "to": [msg.to_email],
                    "subject": msg.subject,
                    "html": msg.html_body,
                    "text": msg.text_body,
                },
                timeout=10.0,
            )
            if response.status_code >= 300:
                logger.error("resend_delivery_failed status=%d type=%s", response.status_code, msg.email_type)
                return False
            return True
        except httpx.HTTPError as exc:
            logger.error("resend_network_error type=%s error=%s", msg.email_type, type(exc).__name__)
            return False

    def _send_via_smtp(self, msg: OutgoingEmail) -> bool:
        if not self.settings.smtp_host:
            logger.error("smtp_host_missing type=%s", msg.email_type)
            return False
        mime = EmailMessage()
        mime["From"] = self.settings.email_from
        mime["To"] = msg.to_email
        mime["Subject"] = msg.subject
        mime.set_content(msg.text_body)
        mime.add_alternative(msg.html_body, subtype="html")
        try:
            with smtplib.SMTP(self.settings.smtp_host, self.settings.smtp_port, timeout=10) as server:
                if self.settings.smtp_use_tls:
                    server.starttls()
                if self.settings.smtp_username:
                    server.login(self.settings.smtp_username, self.settings.smtp_password)
                server.send_message(mime)
            return True
        except (smtplib.SMTPException, OSError) as exc:
            logger.error("smtp_delivery_failed type=%s error=%s", msg.email_type, type(exc).__name__)
            return False

    def _wrap_html(self, title: str, preheader: str, body_html: str) -> str:
        return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width,initial-scale=1" />
  <title>{title}</title>
</head>
<body style="margin:0;padding:0;background:#070b14;color:#e5edf9;font-family:Inter,Segoe UI,Arial,sans-serif;">
  <span style="display:none!important;opacity:0;height:0;width:0;">{preheader}</span>
  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="background:#070b14;padding:32px 16px;">
    <tr>
      <td align="center">
        <table role="presentation" width="100%" style="max-width:560px;background:#0d1424;border:1px solid #1e2a45;border-radius:14px;overflow:hidden;">
          <tr>
            <td style="padding:24px 28px;border-bottom:1px solid #1e2a45;">
              <div style="font-size:18px;font-weight:700;letter-spacing:-0.02em;color:#f8fafc;">
                JEE <span style="color:#60a5fa;">Intelligence</span>
              </div>
              <div style="font-size:12px;color:#8ba0c4;margin-top:4px;">
                Don't just track your marks. Understand your mind.
              </div>
            </td>
          </tr>
          <tr>
            <td style="padding:28px;">
              {body_html}
            </td>
          </tr>
          <tr>
            <td style="padding:18px 28px;background:#090f1d;border-top:1px solid #1e2a45;font-size:12px;color:#7488ad;">
              This is an automated security notification from JEE Intelligence. Please do not reply to this email.
            </td>
          </tr>
        </table>
      </td>
    </tr>
  </table>
</body>
</html>"""

    def send_password_reset_email(self, to_email: str, full_name: str, raw_token: str, ttl_minutes: int) -> bool:
        reset_url = f"{self.settings.frontend_url.rstrip('/')}/reset-password?token={raw_token}"
        subject = "Reset your JEE Intelligence password"
        text_body = (
            f"Hello {full_name},\n\n"
            f"We received a request to reset the password for your JEE Intelligence account.\n\n"
            f"Use the secure link below to choose a new password (valid for {ttl_minutes} minutes, single-use):\n"
            f"{reset_url}\n\n"
            f"If you did not request this password reset, you can safely ignore this email and consider reviewing "
            f"your account security.\n\n"
            f"— JEE Intelligence Security Team"
        )
        body_html = f"""
        <h1 style="margin:0 0 12px;font-size:20px;color:#f8fafc;">Password recovery request</h1>
        <p style="margin:0 0 16px;font-size:14px;line-height:1.6;color:#c3d1e8;">
          Hello {full_name}, we received a request to reset the password for your JEE Intelligence account.
        </p>
        <p style="margin:0 0 22px;font-size:14px;line-height:1.6;color:#c3d1e8;">
          Click the button below to create a new password. This link expires in <strong>{ttl_minutes} minutes</strong> and can only be used once.
        </p>
        <p style="margin:0 0 24px;">
          <a href="{reset_url}" style="display:inline-block;padding:12px 22px;background:#3b82f6;color:#ffffff;text-decoration:none;border-radius:8px;font-weight:600;font-size:14px;">
            Reset Password
          </a>
        </p>
        <p style="margin:0 0 10px;font-size:12px;color:#8ba0c4;">Or copy this link into your browser:</p>
        <p style="margin:0 0 20px;font-size:12px;color:#93c5fd;word-break:break-all;">{reset_url}</p>
        <div style="padding:12px 14px;background:#111b30;border-left:3px solid #f59e0b;border-radius:6px;font-size:12px;line-height:1.5;color:#cbd5e1;">
          <strong>Security notice:</strong> If you did not initiate this request, no changes have been made to your account. You may safely ignore this message.
        </div>
        """
        html_body = self._wrap_html(subject, f"Your password reset link expires in {ttl_minutes} minutes.", body_html)
        return self._send(
            OutgoingEmail(
                to_email=to_email,
                subject=subject,
                html_body=html_body,
                text_body=text_body,
                email_type="password_reset",
            ),
            action_url=reset_url,
        )

    def send_verification_email(self, to_email: str, full_name: str, raw_token: str, ttl_hours: int) -> bool:
        verify_url = f"{self.settings.frontend_url.rstrip('/')}/verify-email?token={raw_token}"
        subject = "Verify your JEE Intelligence email address"
        text_body = (
            f"Hello {full_name},\n\n"
            f"Welcome to JEE Intelligence. Please verify your email address using the link below "
            f"(valid for {ttl_hours} hours, single-use):\n"
            f"{verify_url}\n\n"
            f"If you did not create this account, please ignore this email.\n\n"
            f"— JEE Intelligence"
        )
        body_html = f"""
        <h1 style="margin:0 0 12px;font-size:20px;color:#f8fafc;">Verify your email address</h1>
        <p style="margin:0 0 16px;font-size:14px;line-height:1.6;color:#c3d1e8;">
          Hello {full_name}, thank you for joining JEE Intelligence. Please confirm your email address to activate full security and recovery features.
        </p>
        <p style="margin:0 0 22px;font-size:14px;line-height:1.6;color:#c3d1e8;">
          This verification link expires in <strong>{ttl_hours} hours</strong> and can be used once.
        </p>
        <p style="margin:0 0 24px;">
          <a href="{verify_url}" style="display:inline-block;padding:12px 22px;background:#2563eb;color:#ffffff;text-decoration:none;border-radius:8px;font-weight:600;font-size:14px;">
            Verify Email Address
          </a>
        </p>
        <p style="margin:0 0 10px;font-size:12px;color:#8ba0c4;">Or paste this link into your browser:</p>
        <p style="margin:0 0 20px;font-size:12px;color:#93c5fd;word-break:break-all;">{verify_url}</p>
        <p style="margin:0;font-size:12px;color:#8ba0c4;">If you did not create an account, you can safely ignore this message.</p>
        """
        html_body = self._wrap_html(subject, "Confirm your email address for JEE Intelligence.", body_html)
        return self._send(
            OutgoingEmail(
                to_email=to_email,
                subject=subject,
                html_body=html_body,
                text_body=text_body,
                email_type="email_verification",
            ),
            action_url=verify_url,
        )


email_service = EmailService()
