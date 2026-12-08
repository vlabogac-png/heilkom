import os
import unittest
from unittest.mock import patch

from heilkom import email_service


class EmailServiceRoutingTest(unittest.TestCase):
    @patch.dict(
        os.environ,
        {
            "HEILKOM_SMTP_PRACTITIONER_HOST": "mailpit-practitioner",
            "HEILKOM_SMTP_PRACTITIONER_PORT": "1025",
            "HEILKOM_SMTP_PRACTITIONER_TLS": "false",
            "HEILKOM_SMTP_PRACTITIONER_RECIPIENTS": "test@heilkom.local",
            "HEILKOM_SMTP_PATIENT_HOST": "mailpit-patient",
            "HEILKOM_SMTP_PATIENT_PORT": "1025",
            "HEILKOM_SMTP_PATIENT_TLS": "false",
        },
        clear=False,
    )
    @patch("heilkom.email_service.smtplib.SMTP")
    def test_practitioner_recipient_uses_practitioner_smtp(self, smtp_mock):
        email_service.send_otp_mail(to_email="test@heilkom.local", code="123456")

        smtp_mock.assert_called_once_with("mailpit-practitioner", 1025, timeout=8)

    @patch.dict(
        os.environ,
        {
            "HEILKOM_SMTP_PRACTITIONER_HOST": "mailpit-practitioner",
            "HEILKOM_SMTP_PRACTITIONER_PORT": "1025",
            "HEILKOM_SMTP_PRACTITIONER_TLS": "false",
            "HEILKOM_SMTP_PRACTITIONER_RECIPIENTS": "test@heilkom.local",
            "HEILKOM_SMTP_PATIENT_HOST": "mailpit-patient",
            "HEILKOM_SMTP_PATIENT_PORT": "1025",
            "HEILKOM_SMTP_PATIENT_TLS": "false",
        },
        clear=False,
    )
    @patch("heilkom.email_service.smtplib.SMTP")
    def test_non_practitioner_recipient_uses_patient_smtp(self, smtp_mock):
        email_service.send_invitation_mail(
            to_email="patient@heilkom.local",
            invite_url="http://localhost:8080/register#t=token",
            first_name="Test",
            last_name="Patient",
        )

        smtp_mock.assert_called_once_with("mailpit-patient", 1025, timeout=8)


if __name__ == "__main__":
    unittest.main()
