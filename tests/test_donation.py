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
            assert data["Donation"]["Button"].strip(), f"{lang}.json Donation.Button is empty"
            assert "{url}" in data["Donation"]["Footer"], f"{lang}.json Donation.Footer missing placeholder"
            # Footer should contain a hyperlink (link text is localized per language)
            assert "<a href=" in data["Donation"]["Footer"], f"{lang}.json Donation.Footer missing anchor tag"
            assert "</a>" in data["Donation"]["Footer"], f"{lang}.json Donation.Footer missing closing anchor"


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
        assert 'share-button-white--en.png' in msg
        assert 'target="_blank"' in msg

    def test_footer_language_pl(self):
        msg = self._build_change_message("pl")
        assert "buycoffee.to/inpol-monitor" in msg
        assert "Jeśli uważasz" in msg  # Polish prefix
        assert 'share-button-white--pl.png' in msg

    def test_footer_language_ru(self):
        msg = self._build_change_message("ru")
        assert "buycoffee.to/inpol-monitor" in msg
        assert "инструмент" in msg  # Russian substring

    def test_footer_language_ua(self):
        msg = self._build_change_message("ua")
        assert "buycoffee.to/inpol-monitor" in msg
        assert "інструмент" in msg  # Ukrainian substring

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
            assert 'alt="Buy a coffee for inpol-monitor at buycoffee.to"' in body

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
            assert 'share-button-white--en.png' in body
