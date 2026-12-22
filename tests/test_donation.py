"""Tests for donation feature (DON-01..DON-05)."""

import json
import os
import sys
from pathlib import Path
from unittest.mock import patch

import html as _html

# Ensure src imports work when run from repo root
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


# ---------------------------------------------------------------------------
# DON-01: Configuration
# ---------------------------------------------------------------------------

class TestDonationConfig:
    def test_get_donation_url_default(self):
        with patch.dict(os.environ, {}, clear=True):
            from src.config import get_donation_url
            assert get_donation_url() == "https://buycoffee.to/inpol-monitor/"

    def test_get_donation_url_cannot_be_overridden_by_env(self):
        with patch.dict(os.environ, {"DONATION_URL": "https://example.com/donate"}, clear=True):
            from src.config import get_donation_url
            assert get_donation_url() == "https://buycoffee.to/inpol-monitor/"


# ---------------------------------------------------------------------------
# DON-02: Localization keys exist in all four language bundles
# ---------------------------------------------------------------------------

class TestDonationL10n:
    LANGS = ["en", "pl", "ru", "ua"]

    def test_donation_keys_present_in_all_languages(self):
        base = Path(__file__).resolve().parent.parent
        for lang in self.LANGS:
            data = json.loads((base / f"{lang}.json").read_text(encoding="utf-8-sig"))
            assert "Donation" in data, f"{lang}.json missing Donation key"
            assert "Button" in data["Donation"], f"{lang}.json missing Donation.Button"
            assert "Footer" in data["Donation"], f"{lang}.json missing Donation.Footer"
            assert "EmailFooter" in data["Donation"], f"{lang}.json missing Donation.EmailFooter"
            assert data["Donation"]["Button"].strip(), f"{lang}.json Donation.Button is empty"
            assert "{url}" in data["Donation"]["Footer"], f"{lang}.json Donation.Footer missing placeholder"
            # Footer should contain a hyperlink (link text is localized per language)
            footer = data["Donation"]["Footer"]
            assert '<a href="{url}">' in footer, f"{lang}.json Donation.Footer missing plain anchor tag"
            assert "</a>" in footer, f"{lang}.json Donation.Footer missing closing anchor"
            assert "<img" not in footer, f"{lang}.json Donation.Footer must not contain image markup"
            assert "target=" not in footer, f"{lang}.json Donation.Footer must not contain target attribute"
            assert "style=" not in footer, f"{lang}.json Donation.Footer must not contain inline styles"
            email_footer = data["Donation"]["EmailFooter"]
            assert "{url}" in email_footer
            assert '<a href="{url}"' in email_footer
            assert "<img src=\"https://buycoffee.to/static/img/share/share-button-white--" in email_footer


# ---------------------------------------------------------------------------
# DON-04: Telegram notification footer
# ---------------------------------------------------------------------------

class TestTelegramDonationFooter:
    def _build_change_message(self, lang="en"):
        with patch.dict(os.environ, {"NOTIFICATION_LANGUAGE": lang}, clear=True):
            from src.notifier import TelegramNotifier

            mock_storage = None
            notifier = TelegramNotifier(
                "test:token",
                mock_storage,
            )
            from src.models import Change, ChangeType

            change = Change(
                type=ChangeType.STATUS,
                old_value="1",
                new_value="2",
                description="Status changed",
                field_name="status",
            )
            msg = notifier._build_change_message(
                account_id="account1",
                case_id="CASE-1",
                changes=[change],
                total_changes=1,
                case_type="Pobyt",
                person_first="Jan",
                status="2",
            )
            return msg

    def test_footer_appended_en(self):
        msg = self._build_change_message("en")
        assert "buycoffee.to/inpol-monitor" in msg
        assert "If you find the tool useful" in msg
        assert ">Buy a coffee for inpol-monitor at buycoffee.to</a>" in msg
        assert "Contact the developer: inpol.monitor@gmail.com" in msg
        assert "<img" not in msg

    def test_footer_language_pl(self):
        msg = self._build_change_message("pl")
        assert "buycoffee.to/inpol-monitor" in msg
        assert "Jeśli uważasz" in msg  # Polish prefix
        assert ">Postaw kawę dla inpol-monitor na buycoffee.to</a>" in msg

    def test_footer_language_ru(self):
        msg = self._build_change_message("ru")
        assert "buycoffee.to/inpol-monitor" in msg
        assert ">Сделайте пожертвование at buycoffee.to</a>" in msg

    def test_footer_language_ua(self):
        msg = self._build_change_message("ua")
        assert "buycoffee.to/inpol-monitor" in msg
        assert ">Зробіть пожертвування at buycoffee.to</a>" in msg

    def test_footer_does_not_use_donation_url_env_override(self):
        with patch.dict(
            os.environ,
            {"NOTIFICATION_LANGUAGE": "ru", "DONATION_URL": "https://donate.example.com/x"},
            clear=True,
        ):
            from src.notifier import TelegramNotifier
            from src.models import Change, ChangeType

            notifier = TelegramNotifier("test:token", None)
            change = Change(
                type=ChangeType.STATUS,
                old_value="1",
                new_value="2",
                description="Status changed",
                field_name="status",
            )
            msg = notifier._build_change_message(
                account_id="account1",
                case_id="CASE-1",
                changes=[change],
                total_changes=1,
                case_type="Pobyt",
                person_first="Jan",
                status="2",
            )
            assert "https://buycoffee.to/inpol-monitor/" in msg
            assert "https://donate.example.com/x" not in msg


# ---------------------------------------------------------------------------
# DON-05: Email notification footer
# ---------------------------------------------------------------------------

class TestEmailDonationFooter:
    def test_change_email_has_footer_en(self):
        with patch.dict(os.environ, {"NOTIFICATION_LANGUAGE": "en"}, clear=True):
            from src.email_notifier import EmailNotifier

            cfg = {
                "host": "smtp.example.com",
                "port": 587,
                "username": "u",
                "password": "p",
                "from_addr": "from@example.com",
                "to_addr": "to@example.com",
            }
            en = EmailNotifier(cfg)
            body = en._format_change_email(
                account_id="account1",
                case_id="CASE-1",
                case_type="Pobyt",
                person_first="Jan",
                changes=[{"type": "status", "old_value": "1", "new_value": "2", "description": "Status"}],
                status="2",
            )
            assert "buycoffee.to/inpol-monitor" in body
            assert "If you find the tool useful" in body
            assert 'href="https://buycoffee.to/inpol-monitor/"' in body
            assert 'src="https://buycoffee.to/static/img/share/share-button-white--en.png"' in body
            assert 'alt="Buy a coffee for inpol-monitor at buycoffee.to"' in body
            assert 'href="mailto:inpol.monitor@gmail.com"' in body

    def test_error_email_has_footer(self):
        with patch.dict(os.environ, {"NOTIFICATION_LANGUAGE": "en"}, clear=True):
            from src.email_notifier import EmailNotifier

            cfg = {
                "host": "smtp.example.com",
                "port": 587,
                "username": "u",
                "password": "p",
                "from_addr": "from@example.com",
                "to_addr": "to@example.com",
            }
            en = EmailNotifier(cfg)
            body = en._format_error_email(
                account_id="account1",
                case_id="CASE-1",
                error_message="boom",
                error_type="RuntimeError",
            )
            assert "buycoffee.to/inpol-monitor" in body
            assert 'src="https://buycoffee.to/static/img/share/share-button-white--en.png"' in body

    def test_combined_email_appends_email_image_footer(self):
        from src.email_notifier import EmailNotifier

        notifier = EmailNotifier({
            "host": "smtp.example.com",
            "username": "u",
            "password": "p",
            "from_addr": "from@example.com",
            "to_addr": "to@example.com",
        })
        captured = {}
        notifier._send_email = lambda subject, body: captured.update(
            subject=subject, body=body
        ) or True

        assert notifier.send_combined_notification([], [], "Combined notification")
        assert "Combined notification" in captured["body"]
        assert 'href="https://buycoffee.to/inpol-monitor/"' in captured["body"]
        assert 'src="https://buycoffee.to/static/img/share/share-button-white--en.png"' in captured["body"]
        assert 'href="mailto:inpol.monitor@gmail.com"' in captured["body"]
        assert "Accounts:" not in captured["body"]
