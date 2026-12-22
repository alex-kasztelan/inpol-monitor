"""Tests for Telegram notification module."""

import os
os.environ["LANGUAGE"] = "en"

from unittest.mock import MagicMock, patch

import pytest

from src.models import Change, ChangeType
from src.notifier import (
    CaseInfo,
    ChangeNotifier,
    MockBot,
    TelegramNotifier,
    _telegram_text_length,
)

# Load real credentials from .env
ENV_FILE = os.path.join(os.path.dirname(__file__), '..', '.env')
from dotenv import load_dotenv
load_dotenv(ENV_FILE)  # Load .env file at module level

# Get real credentials once at module level (before any mocking)
REAL_TELEGRAM_USER_ID = os.getenv("TELEGRAM_USER_ID", "123456789")
REAL_TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "test:token")


class TestChangeNotifier:
    """Tests for ChangeNotifier base class."""

    def test_base_class_exists(self):
        """Test that ChangeNotifier is a base class."""
        assert issubclass(ChangeNotifier, object)


class TestTelegramNotifier:
    """Tests for TelegramNotifier."""

    def test_init_with_token(self, monkeypatch):
        """Test initialization with bot token."""
        # Use test Telegram credentials to ensure MockBot is used
        test_user_id = "123456789"
        test_bot_token = "test:test-token"
        monkeypatch.setattr("os.environ", MagicMock(get={
            "TELEGRAM_USER_ID": test_user_id,
            "TELEGRAM_BOT_TOKEN": test_bot_token,
        }))

        notifier = TelegramNotifier(test_bot_token)

        # Verify bot is MockBot for test tokens
        assert isinstance(notifier.bot, MockBot)
        assert notifier.message_count == 0
        assert notifier._cases_to_notify == []
        assert notifier._messages_sent == []

    def test_on_change_accumulates_cases(self, monkeypatch):
        """Test on_change accumulates cases for batched notification."""
        # Use test Telegram credentials to ensure MockBot is used
        test_user_id = "123456789"
        test_bot_token = "test:test-token"
        monkeypatch.setenv("TELEGRAM_USER_ID", test_user_id)
        monkeypatch.setenv("TELEGRAM_BOT_TOKEN", test_bot_token)

        notifier = TelegramNotifier(test_bot_token)

        # Call on_change for two different cases
        notifier.on_change(
            "acc1",
            "karol@test.org",
            "case1",
            [Change.model_validate({"type": "status", "old_value": "old", "new_value": "new", "description": "test"})],
            case_type="Test Type",
            person_first="John",
            case_url="https://inpol.mazowieckie.pl/home/cases/case1",
            status="1"
        )
        notifier.on_change(
            "acc1",
            "karol@test.org",
            "case2",
            [Change.model_validate({"type": "new_document", "old_value": None, "new_value": "doc.pdf", "description": "test"})],
            case_type="Other Type",
            person_first="Jane",
            case_url="https://inpol.mazowieckie.pl/home/cases/case2",
            status="2"
        )

        # Cases should be accumulated
        assert len(notifier._cases_to_notify) == 2

        # No messages sent yet (need to call send_all_notifications)
        assert len(notifier._messages_sent) == 0

    def test_send_all_notifications_sends_combined_message(self, monkeypatch):
        """Test send_all_notifications sends single combined message."""
        test_user_id = "123456789"
        test_bot_token = "test:test-token"
        monkeypatch.setenv("TELEGRAM_USER_ID", test_user_id)
        monkeypatch.setenv("TELEGRAM_BOT_TOKEN", test_bot_token)

        notifier = TelegramNotifier(test_bot_token)

        # Add two cases
        notifier.on_change(
            "acc1",
            "karol@test.org",
            "case1",
            [Change.model_validate({"type": "status", "old_value": "old", "new_value": "new", "description": "test"})],
            case_type="Test Type",
            person_first="John",
            case_url="https://inpol.mazowieckie.pl/home/cases/case1",
            status="1"
        )
        notifier.on_change(
            "acc1",
            "karol@test.org",
            "case2",
            [],
            case_type="Other Type",
            person_first="Jane",
            case_url="https://inpol.mazowieckie.pl/home/cases/case2",
            status="2"
        )

        # Send all notifications
        notifier.send_all_notifications()

        # Verify message sent
        assert len(notifier._messages_sent) == 1

        # Verify combined message format
        msg = notifier._messages_sent[0]["message"]
        assert "Summary:" in msg
        assert "<b>1</b> change(s) in" in msg
        assert "<a href=" in msg
        assert "case1" in msg
        assert "case2" in msg
        assert "Case Details:" in msg
        assert "Case ID: case1" in msg
        assert "Case ID: case2" in msg
        assert "Buy a coffee for inpol-monitor at buycoffee.to" in msg

    def test_summary_entries_are_kept_intact_across_chunks(self):
        notifier = TelegramNotifier("test:test-token")
        cases = [
            CaseInfo(
                case_id=f"case{index}",
                account_id="acc1",
                case_type="Test Type",
                person_first="Alex",
                changes=[],
                total_changes=0,
                account_login=letter * 2200,
                case_url=f"https://example.com/cases/{index}",
            )
            for index, letter in ((1, "A"), (2, "B"))
        ]

        messages = notifier._build_telegram_messages(cases)

        assert len(messages) == 2
        assert all(_telegram_text_length(message) <= 4000 for message in messages)
        assert "A" * 100 in messages[0]
        assert "A" * 100 not in messages[1]
        assert "B" * 100 not in messages[0]
        assert "B" * 100 in messages[1]

    def test_telegram_text_length_counts_rendered_text_not_markup_or_link_targets(self):
        message = '<b>A &amp; B</b> <a href="' + ("https://example.com/" + "x" * 5000) + '">case</a>'

        assert _telegram_text_length(message) == len("A & B case")
        assert _telegram_text_length("🎉") == 2

    def test_long_notifications_chunk_telegram_but_keep_email_combined(self, monkeypatch):
        monkeypatch.setenv("TELEGRAM_USER_ID", "123456789")
        notifier = TelegramNotifier("test:test-token")
        notifier.email_enabled = True
        notifier.email_notifier = MagicMock()
        cases = [
            CaseInfo(
                case_id=f"case{index}",
                account_id="acc1",
                case_type="T" * 1900,
                person_first="Alex",
                changes=[],
                total_changes=0,
                account_login="alex@example.com",
                case_url=f"https://example.com/cases/{index}",
            )
            for index in (1, 2)
        ]
        notifier._cases_to_notify = cases

        notifier.send_all_notifications()

        telegram_messages = [
            sent["message"] for sent in notifier._messages_sent if sent["type"] == "change"
        ]
        assert len(telegram_messages) == 2
        assert all(_telegram_text_length(message) <= 4000 for message in telegram_messages)
        assert "Case ID: case1" in telegram_messages[0]
        assert "Case ID: case2" not in telegram_messages[0]
        assert "Case ID: case2" in telegram_messages[1]
        assert len(notifier.bot._messages) == 2
        assert [sent["text"] for sent in notifier.bot._messages] == telegram_messages
        assert all("<img" not in message for message in telegram_messages)
        assert any('href="https://buycoffee.to/inpol-monitor/"' in message for message in telegram_messages)

        notifier.email_notifier.send_combined_notification.assert_called_once()
        email_body = notifier.email_notifier.send_combined_notification.call_args.kwargs["html_body"]
        assert "Case ID: case1" in email_body
        assert "Case ID: case2" in email_body
        assert "Buy a coffee for inpol-monitor at buycoffee.to" not in email_body
        assert _telegram_text_length(email_body) > 4000

    def test_oversized_case_details_split_only_between_change_entries(self):
        notifier = TelegramNotifier("test:test-token")
        case = CaseInfo(
            case_id="large-case",
            account_id="acc1",
            case_type="Residence permit",
            person_first="Alex",
            changes=[
                Change.model_validate({
                    "type": "question_asked",
                    "old_value": None,
                    "new_value": None,
                    "description": "A" * 2200,
                }),
                Change.model_validate({
                    "type": "question_asked",
                    "old_value": None,
                    "new_value": None,
                    "description": "B" * 2200,
                }),
            ],
            total_changes=2,
            account_login="alex@example.com",
            case_url="https://example.com/cases/large-case",
            status="4",
        )

        messages = notifier._build_telegram_messages([case])

        assert len(messages) == 2
        assert all(_telegram_text_length(message) <= 4000 for message in messages)
        assert ("A" * 100) in messages[0]
        assert ("B" * 100) not in messages[0]
        assert ("B" * 100) in messages[1]
        assert ("A" * 100) not in messages[1]
        assert "Case ID: large-case" in messages[0]
        assert "Case ID: large-case" in messages[1]

    def test_details_over_target_but_under_api_max_still_split_between_changes(self):
        notifier = TelegramNotifier("test:test-token")
        case = CaseInfo(
            case_id="boundary-case",
            account_id="acc1",
            case_type="T" * 3800,
            person_first="A",
            changes=[
                Change.model_validate({
                    "type": "question_asked",
                    "old_value": None,
                    "new_value": None,
                    "description": "A" * 100,
                }),
                Change.model_validate({
                    "type": "question_asked",
                    "old_value": None,
                    "new_value": None,
                    "description": "B" * 100,
                }),
            ],
            total_changes=2,
            account_login="alex@example.com",
            case_url="https://example.com/cases/boundary-case",
        )

        messages = notifier._build_telegram_messages([case])
        detail_messages = [
            message for message in messages if "Case ID: boundary-case" in message
        ]

        assert len(detail_messages) == 2
        assert all(_telegram_text_length(message) <= 4000 for message in messages)
        assert "A" * 100 in detail_messages[0]
        assert "B" * 100 not in detail_messages[0]
        assert "B" * 100 in detail_messages[1]
        assert "A" * 100 not in detail_messages[1]
        assert "Case ID: boundary-case" in detail_messages[1]

    def test_donation_footer_is_sent_as_a_separate_final_message_when_needed(self):
        notifier = TelegramNotifier("test:test-token")
        case = CaseInfo(
            case_id="footer-case",
            account_id="acc1",
            case_type="T" * 3700,
            person_first="Alex",
            changes=[],
            total_changes=0,
            account_login="alex@example.com",
            case_url="https://example.com/cases/footer-case",
        )

        messages = notifier._build_telegram_messages([case])

        assert len(messages) == 2
        assert _telegram_text_length(messages[0]) <= 4000
        assert _telegram_text_length(messages[1]) <= 4000
        assert "Case ID: footer-case" in messages[0]
        assert "Case ID: footer-case" not in messages[1]
        assert "Buy a coffee for inpol-monitor at buycoffee.to" in messages[1]

    def test_individual_change_over_telegram_hard_limit_is_logged_and_email_still_sends(
        self, monkeypatch, caplog
    ):
        monkeypatch.setenv("TELEGRAM_USER_ID", "123456789")
        notifier = TelegramNotifier("test:test-token")
        notifier.email_enabled = True
        notifier.email_notifier = MagicMock()
        notifier._cases_to_notify = [
            CaseInfo(
                case_id="oversized-change",
                account_id="acc1",
                case_type="Residence permit",
                person_first="Alex",
                changes=[
                    Change.model_validate({
                        "type": "question_asked",
                        "old_value": None,
                        "new_value": None,
                        "description": "X" * 4200,
                    })
                ],
                total_changes=1,
                account_login="alex@example.com",
                case_url="https://example.com/cases/oversized-change",
            )
        ]

        notifier.send_all_notifications()

        assert not notifier._messages_sent
        assert "Could not build Telegram notification within message limits" in caplog.text
        notifier.email_notifier.send_combined_notification.assert_called_once()

    def test_on_error_sends_error_notification(self):
        """Test on_error triggers error notification."""
        # Use test Telegram credentials to ensure MockBot is used
        test_user_id = "123456789"
        test_bot_token = "test:test-token"
        notifier = TelegramNotifier(test_bot_token)

        # Call on_error
        notifier.on_error("acc1", "case1", Exception("test error"), "LOGIN_ERROR")

        # Verify notification sent
        assert len(notifier._messages_sent) == 1

        # Verify message type
        assert notifier._messages_sent[0]["type"] == "error"

    def test_build_single_message_format(self):
        """Test combined message formatting."""
        test_user_id = "123456789"
        test_bot_token = "test:test-token"
        notifier = TelegramNotifier(test_bot_token)

        from src.notifier import CaseInfo
        cases = [
            CaseInfo(
                case_id="case1",
                account_id="acc1",
                case_type="Test Type",
                person_first="John",
                changes=[
                    Change.model_validate({"type": "status", "old_value": "In process", "new_value": "Accepted", "description": "Status changed"})
                ],
                total_changes=1,
                account_login="karol@test.org",
                case_url="https://inpol.mazowieckie.pl/home/cases/case1"
            ),
            CaseInfo(
                case_id="case2",
                account_id="acc1",
                case_type="Other Type",
                person_first="Jane",
                changes=[],
                total_changes=0,
                account_login="karol@test.org",
                case_url="https://inpol.mazowieckie.pl/home/cases/case2"
            ),
        ]

        message = notifier._build_single_message(cases)

        # Verify structure
        assert "Summary:" in message
        assert "<b>1</b> change(s) in <a href=" in message
        assert "(<b>karol@test.org</b>)" in message
        assert "<b>0</b> change(s) in <a href=" in message
        assert "case1" in message
        assert "Case Details:" in message
        assert "Case ID: case1" in message
        assert "Type: <b>Test Type</b>" in message
        assert "Person: <b>John</b>" in message
        assert "Case ID: case2" in message
        assert "* Status: In process -> Accepted" in message
        # Account should NOT be in Case Details (it's in summary now)
        assert "Account:" not in message

    def test_build_error_message(self):
        """Test error message formatting."""
        # Use test Telegram credentials to ensure MockBot is used
        test_user_id = "123456789"
        test_bot_token = "test:test-token"
        notifier = TelegramNotifier(test_bot_token)

        error = Exception("Login failed")
        message = notifier._build_error_message("acc1", "CASE-123", error, "LOGIN_ERROR")

        # Verify message structure
        assert "[CASE-123]" in message
        assert "Error:" in message
        assert "LOGIN_ERROR: Login failed" in message

    def test_reset_clears_accumulated_cases(self):
        """Test reset clears accumulated cases."""
        # Use test Telegram credentials to ensure MockBot is used
        test_user_id = "123456789"
        test_bot_token = "test:test-token"
        notifier = TelegramNotifier(test_bot_token)

        # Add a case
        notifier.on_change("acc1", "karol@test.org", "case1", [Change.model_validate({"type": "status", "old_value": "old", "new_value": "new", "description": "test"})], status="1")
        assert len(notifier._cases_to_notify) == 1

        notifier.reset()

        # After reset, cases_to_notify should be empty
        assert notifier._cases_to_notify == []
        assert notifier._messages_sent == []

    def test_bot_instance_is_created(self):
        """Verify bot instance is created correctly."""
        # Use test Telegram credentials to ensure MockBot is used
        test_user_id = "123456789"
        test_bot_token = "test:test-token"
        notifier = TelegramNotifier(test_bot_token)
        # For test tokens, bot should be MockBot instance
        assert isinstance(notifier.bot, MockBot)

    def test_on_change_with_error_message(self):
        """Test on_change with error_message for inaccessible cases."""
        test_user_id = "123456789"
        test_bot_token = "test:test-token"
        notifier = TelegramNotifier(test_bot_token)

        # Add a case with error (authentication failed)
        notifier.on_change(
            account_id="account1",
            account_login="karol@test.org",
            case_id="CASE-123",
            changes=[],
            case_type="",
            person_first="",
            case_url="https://inpol.mazowieckie.pl/home/cases/CASE-123",
            error_message="Account authentication failed or session unavailable"
        )

        assert len(notifier._cases_to_notify) == 1
        case = notifier._cases_to_notify[0]
        assert case.error_message == "Account authentication failed or session unavailable"

    def test_build_single_message_with_error_cases(self):
        """Test combined message formatting with inaccessible cases."""
        test_user_id = "123456789"
        test_bot_token = "test:test-token"
        notifier = TelegramNotifier(test_bot_token)

        from src.notifier import CaseInfo
        cases = [
            CaseInfo(
                case_id="case1",
                account_id="acc1",
                case_type="Test Type",
                person_first="John",
                changes=[],
                total_changes=0,
                account_login="karol@test.org",
                case_url="https://inpol.mazowieckie.pl/home/cases/case1",
                error_message="Account authentication failed or session unavailable"
            ),
            CaseInfo(
                case_id="case2",
                account_id="acc1",
                case_type="Other Type",
                person_first="Jane",
                changes=[Change.model_validate({"type": "status", "old_value": "In process", "new_value": "Accepted", "description": "Status changed"})],
                total_changes=1,
                account_login="karol@test.org",
                case_url="https://inpol.mazowieckie.pl/home/cases/case2"
            ),
        ]

        message = notifier._build_single_message(cases)

        # Verify summary shows error message for inaccessible case
        assert "Unable to access the case" in message
        assert "case1" in message
        assert "karol@test.org" in message
        assert "Account authentication failed" in message

        # Verify normal case shows changes
        assert "<b>1</b> change(s) in" in message
        assert "case2" in message

        # Verify case details section shows error for case1
        assert "Case Details:" in message
        assert "Case ID: case1" in message
        assert "Error: Account authentication failed" in message

        # Verify case2 details still show changes
        assert "Case ID: case2" in message
        assert "* Status: In process -> Accepted" in message


# Run tests
if __name__ == "__main__":
    pytest.main([__file__, "-v"])
