"""Telegram notification layer for Inpol Monitor.

This module provides Telegram integration using aiogram 3.x for
sending formatted change notifications and error reports.
"""

import html
import logging
import os
from html.parser import HTMLParser
from datetime import datetime, timezone
from typing import List, Any, Callable, Optional

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from dotenv import load_dotenv
from src.models import Change, ChangeType
from src.storage import SnapshotRepository
from src.config import get_email_enabled, get_smtp_config, get_authorized_telegram_users, get_donation_url, get_datetime_format
from src.email_notifier import EmailNotifier

try:
    from src.localization import t as _t, get_status_label, get_question_title, get_question_status
    _USE_L10N = True
except ImportError:
    _USE_L10N = False
    def _t(key, default=None, language=None):
        return default or key

logger = logging.getLogger(__name__)


def get_notification_language() -> str:
    """Get language for notifications (separate from web UI language).
    
    Returns:
        Language code for notifications (defaults to 'en')
    """
    return os.getenv("NOTIFICATION_LANGUAGE", "en")


def _tn(key: str, default: str = None) -> str:
    """Get translated string using notification language.
    
    Args:
        key: Translation key (dot-separated path)
        default: Default value if key not found
    
    Returns:
        Translated string in notification language
    """
    if _USE_L10N:
        return _t(key, default, language=get_notification_language())
    return default or key


def _get_donation_footer() -> str:
    """Build localized donation footer for notifications.

    Returns:
        Footer text in notification language with {url} substituted
        with the application's fixed donation URL.
    """
    donation_url = get_donation_url()
    footer_text = _tn(
        "Donation.Footer",
        "If you find the tool useful, please consider contributing to its further improvement. "
        "I welcome any ideas or suggestions for enhancing the solution. "
        "Your support for the development of this tool is greatly appreciated - "
        "<a href='{url}'>Make a donation</a>",
    )
    footer = "\n\n" + footer_text.replace("{url}", donation_url)
    return footer + "\nContact the developer: inpol.monitor@gmail.com"


def _append_donation_footer(message: str) -> str:
    """Append donation footer to a notification message."""
    return message + _get_donation_footer()


TELEGRAM_MESSAGE_TARGET = 4000
TELEGRAM_MESSAGE_MAX = 4096


class _VisibleTextParser(HTMLParser):
    """Collect rendered text while ignoring HTML formatting and link targets."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []

    def handle_data(self, data: str) -> None:
        self.parts.append(data)


def _telegram_text_length(message: str) -> int:
    """Count rendered text in UTF-16 units after HTML entities are parsed."""
    parser = _VisibleTextParser()
    parser.feed(message)
    parser.close()
    return len("".join(parser.parts).encode("utf-16-le")) // 2


def _notification_intro(cases) -> str:
    decision_ids = ("10", "11", "12")
    has_decision = any(
        any(change.type == ChangeType.STATUS and change.new_value in decision_ids for change in case.changes)
        for case in cases
    )
    if has_decision:
        congrats = _tn(
            "Notification.Congratulations",
            "Congratulations!!! you have got a decision!",
        )
        return congrats + "\n\n"
    return "Summary:\n"


def _case_summary_entry(case) -> str:
    account_display = case.account_login if case.account_login else case.account_id
    if case.error_message:
        return (
            f"Unable to access the case <a href=\"{html.escape(case.case_url)}\">"
            f"{html.escape(case.case_id)}</a> (<b>{html.escape(account_display)}</b>): "
            f"{html.escape(case.error_message)}\n"
        )
    return (
        f"<b>{case.total_changes}</b> change(s) in "
        f"<a href=\"{html.escape(case.case_url)}\">{html.escape(case.case_id)}</a> "
        f"(<b>{html.escape(account_display)}</b>)\n"
    )


def _format_notification_datetime(value) -> str:
    if not value:
        return ""
    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        local = value.astimezone()
        return local.strftime(get_datetime_format())
    return str(value)


def _case_detail_components(case):
    """Return a case's fixed heading and indivisible change-detail lines."""
    prefix = f"Case ID: {html.escape(case.case_id)}\n"
    if case.error_message:
        return prefix + f"Error: {html.escape(case.error_message)}\n", []

    prefix += f"Type: <b>{html.escape(case.case_type)}</b>\n"
    if case.status:
        status_label = _tn(f"Cases.States.{case.status}", case.status)
        prefix += (
            f"Status: <b>{html.escape(case.status)} - "
            f"{html.escape(status_label)}</b>\n"
        )
    prefix += f"Person: <b>{html.escape(case.person_first)}</b>\n"

    if not case.changes:
        return prefix, ["(no changes)\n"]

    details = []
    for change in case.changes:
        if change.type == ChangeType.STATUS:
            details.append(
                f"* Status: {html.escape(change.old_value)} -> "
                f"{html.escape(change.new_value)}\n"
            )
        elif change.type == ChangeType.NEW_DOCUMENT:
            details.append(f"* New document: {html.escape(change.new_value)}\n")
        elif change.type == ChangeType.UPDATED_AT_CHANGE:
            old_val = _format_notification_datetime(change.old_value)
            new_val = _format_notification_datetime(change.new_value)
            details.append(f"* Date change: {old_val} -> {new_val}\n")
        else:
            details.append(f"* {html.escape(change.description)}\n")
    return prefix, details


# Store env values in a dict for easier mocking in tests
_env_values = {}


def get_env(key: str, default: str = None) -> str:
    """Get environment variable value.

    Args:
        key: Environment variable key
        default: Default value if key is not found

    Returns:
        Environment variable value or default
    """
    logger.debug(f"Getting env var {key}. _env_values has {len(_env_values)} items. os.environ has {len(os.environ)} items.")
    logger.debug(f"_env_values contains '{key}': {key in _env_values}")
    logger.debug(f"os.environ contains '{key}': {key in os.environ}")
    
    # First check in our cached env values (for test mocking)
    if key in _env_values:
        value = _env_values[key]
        logger.debug(f"Found in _env_values: {value}")
    else:
        # Fall back to actual environment variables
        value = os.environ.get(key, default)
        logger.debug(f"Found in os.environ: {value}")
    
    logger.debug(f"get_env({key}) = {value} (default={default})")
    return value


def load_env_values():
    """Load environment variables from .env file.

    This function should be called before any notifier is created
    to ensure tests can mock the environment.
    """
    load_dotenv()
    # Copy env values to _env_values dict
    global _env_values
    _env_values = dict(os.environ)


# Load environment variables
load_dotenv()
logger.debug(f"Environment variables loaded: TELEGRAM_BOT_TOKEN={'set' if os.getenv('TELEGRAM_BOT_TOKEN') else 'not set'}, TELEGRAM_USER_ID={os.getenv('TELEGRAM_USER_ID')}")
logger.debug(f"All os.environ keys containing 'TELEGRAM': {[k for k in os.environ.keys() if 'TELEGRAM' in k]}")


def _resolve_chat_id(user_id: str):
    """Resolve user_id string to chat_id (int or string with @).
    
    Handles: numeric IDs, @usernames, bot names, and plain usernames.
    
    Args:
        user_id: Can be numeric string, @username, or bot name
        
    Returns:
        int for numeric IDs, string for @username or bot name
    """
    user_id = user_id.strip()
    if user_id.startswith("bot") or user_id.startswith("@"):
        return user_id
    # Check if purely numeric
    if user_id.isdigit():
        return int(user_id)
    # Assume username without @ - prepend it
    return f"@{user_id}"


class MockBot:
    """Mock Bot for testing TelegramNotifier."""

    def __init__(self, token: str):
        """Initialize mock bot.

        Args:
            token: Bot token (not validated)
        """
        self.token = token
        self._messages = []

    def send_message(self, chat_id: int, text: str, parse_mode=None):
        """Send a test message.

        Args:
            chat_id: Telegram user ID
            text: Message text
            parse_mode: Parse mode (HTML or Markdown)
        """
        self._messages.append({"chat_id": chat_id, "text": text, "parse_mode": parse_mode})
        return self

    def send_message_async(self, chat_id: int, text: str, parse_mode=None):
        """Async send message (mock).

        Args:
            chat_id: Telegram user ID
            text: Message text
            parse_mode: Parse mode (HTML or Markdown)
        """
        self.send_message(chat_id, text, parse_mode)
        return self


class ChangeNotifier:
    """Abstract base class for notification handlers."""

    def __init__(self):
        """Initialize notification handler."""
        pass

    def send_notification(self, account_id: str, case_id: str, error: Exception) -> None:
        """Base method for sending notifications.

        Args:
            account_id: Account identifier
            case_id: Case identifier
            error: Exception that triggered the notification
        """
        logger.error(f"Notification not implemented for {type(self).__name__}")

    def format_message(self, message_type: str, data: dict) -> str:
        """Base method for formatting notification messages.

        Args:
            message_type: Type of message (change or error)
            data: Data to format in message

        Returns:
            Formatted message string
        """
        return f"[Not implemented: {message_type}]"


class CaseInfo:
    """Container for case information used in notifications."""

    def __init__(
        self,
        case_id: str,
        account_id: str,
        case_type: str,
        person_first: str,
        changes: List[Change],
        total_changes: int,
        account_login: str = "",
        case_url: str = "",
        error_message: str = None,
        status: str = ""
    ):
        self.case_id = case_id
        self.account_id = account_id
        self.account_login = account_login
        self.case_type = case_type
        self.person_first = person_first
        self.changes = changes
        self.total_changes = total_changes
        self.case_url = case_url
        self.error_message = error_message
        self.status = status


class TelegramNotifier(ChangeNotifier):
    """Telegram notification handler using aiogram 3.x.

    Sends formatted Markdown messages for:
    - Change notifications (batched per account)
    - Error notifications
    """

    def __init__(self, token: str, storage: SnapshotRepository = None, base_url: str = "https://inpol.mazowieckie.pl"):
        """Initialize Telegram notifier.

        Args:
            token: Telegram bot token from .env
            storage: Optional SnapshotRepository for error context
            base_url: Base URL for building case hyperlinks
        """
        self.token = token
        self.storage = storage
        self.base_url = base_url
        self.message_count = 0
        self._cases_to_notify = []

        # Initialize email notifier if enabled
        try:
            self.email_enabled = get_email_enabled()
            logger.info(f"EMAIL_ENABLED check: {self.email_enabled}")
            if self.email_enabled:
                smtp_config = get_smtp_config()
                logger.info(f"SMTP config: {smtp_config}")
                self.email_notifier = EmailNotifier(smtp_config)
                logger.info(f"Email notifier enabled: {self.email_notifier.enabled}")
            else:
                self.email_notifier = None
        except Exception as e:
            logger.warning(f"Failed to initialize email notifier: {e}")
            self.email_enabled = False
            self.email_notifier = None

        # Initialize aiogram Bot instance (aiogram 3.x)
        # For testing, we use a mock that doesn't validate tokens
        if token.startswith("test:"):
            # Use mock for testing
            self.bot = MockBot(token=token)
        else:
            # Use real aiogram Bot for production
            from aiogram import Bot
            self.bot = Bot(token=token)

        # Store messages for testing
        self._messages_sent = []

        logger.info(f"TelegramNotifier initialized with token starting with {token[:8]}...")

    def on_change(
        self,
        account_id: str,
        account_login: str,
        case_id: str,
        changes: List[Change],
        case_type: str = "",
        person_first: str = "",
        case_url: str = "",
        error_message: str = None,
        status: str = ""
    ) -> None:
        """Callback invoked when changes are detected.

        Accumulates all cases and sends a single notification for all of them.

        Args:
            account_id: Account identifier (e.g., "account1")
            account_login: Account login email (e.g., "karol@test.org")
            case_id: Case identifier
            changes: List of detected changes for this case
            case_type: Type of case
            person_first: First name of person
            case_url: URL to case JSON endpoint
            status: Case status code
        """
        # Build case URL if not provided
        if not case_url:
            case_url = f"{self.base_url}/home/cases/{case_id}"

        case_info = CaseInfo(
            case_id=case_id,
            account_id=account_id,
            case_type=case_type,
            person_first=person_first,
            changes=changes,
            total_changes=len(changes),
            account_login=account_login,
            case_url=case_url,
            error_message=error_message,
            status=status
        )
        self._cases_to_notify.append(case_info)

    def send_all_notifications(self) -> None:
        """Send Telegram chunks and one combined email for accumulated cases."""
        if not self._cases_to_notify:
            return

        try:
            telegram_messages = self._build_telegram_messages(self._cases_to_notify)
        except ValueError:
            logger.exception("Could not build Telegram notification within message limits")
            telegram_messages = []

        case_ids = [case.case_id for case in self._cases_to_notify]
        for message in telegram_messages:
            self._messages_sent.append({
                "type": "change",
                "cases": case_ids,
                "message": message,
            })

        # Send to Telegram - all authorized users
        target_users = get_authorized_telegram_users()
        if not target_users:
            target_users = [get_env("TELEGRAM_USER_ID", "1234567890")]

        from aiogram.enums import ParseMode
        import asyncio
        import concurrent.futures

        # Collect all results first
        results = []
        for user_id in target_users:
            try:
                chat_id = _resolve_chat_id(user_id)
                results.append((user_id, chat_id, None))
            except Exception as e:
                results.append((user_id, None, e))
        
        # Send each chunk sequentially for each recipient.
        if not isinstance(self.bot, MockBot):
            async def _send_all():
                for user_id, chat_id, err in results:
                    if err:
                        logger.error(f"Failed to send to {user_id}: {err}")
                        continue
                    for index, message in enumerate(telegram_messages, start=1):
                        try:
                            await self.bot.send_message(
                                chat_id=chat_id,
                                text=message,
                                parse_mode=ParseMode.HTML,
                            )
                            logger.info(
                                "Combined notification part %s/%s sent for %s cases to user %s",
                                index,
                                len(telegram_messages),
                                len(self._cases_to_notify),
                                user_id,
                            )
                        except Exception as e:
                            logger.error(
                                "Failed to send notification part %s/%s to %s: %s",
                                index,
                                len(telegram_messages),
                                user_id,
                                e,
                            )

            asyncio.run(_send_all())
        else:
            # Mock bot - send synchronously
            for user_id, chat_id, err in results:
                if err:
                    logger.error(f"Failed to send to {user_id}: {err}")
                    continue
                for index, message in enumerate(telegram_messages, start=1):
                    try:
                        self.bot.send_message(chat_id=chat_id, text=message, parse_mode="HTML")
                        logger.info(
                            "Combined notification part %s/%s sent for %s cases to user %s",
                            index,
                            len(telegram_messages),
                            len(self._cases_to_notify),
                            user_id,
                        )
                    except Exception as e:
                        logger.error(
                            "Failed to send notification part %s/%s to %s: %s",
                            index,
                            len(telegram_messages),
                            user_id,
                            e,
                        )

        # Send one combined email when enabled.
        if self.email_enabled and self.email_notifier:
            logger.info(f"Email enabled, sending combined email for {len(self._cases_to_notify)} cases")

            # Build combined email content (same format as Telegram)
            html_body = self._build_single_message(
                self._cases_to_notify, include_donation_footer=False
            )

            # Collect account logins for email
            account_logins = []
            for c in self._cases_to_notify:
                login = c.account_login if c.account_login else c.account_id
                if login and login not in account_logins:
                    account_logins.append(login)

            # Send single email with summary
            result = self.email_notifier.send_combined_notification(
                account_logins=account_logins,
                cases=self._cases_to_notify,
                html_body=html_body,
            )
            logger.info(f"Combined email result: {result}")

        # Clear accumulated cases after sending
        self._cases_to_notify = []

    def on_error(self, account_id: str, case_id: str, error: Exception, error_type: str) -> None:
        """Callback invoked when an error occurs.

        Args:
            account_id: Account identifier
            case_id: Case identifier
            error: Exception that occurred
            error_type: Type of error
        """
        self.send_error_notification_sync(account_id, case_id, error, error_type)

    def reset(self) -> None:
        """Reset the notification aggregator for a new check cycle.

        Clears accumulated changes before a new check cycle.
        """
        self._cases_to_notify = []
        self._messages_sent = []

    async def close(self) -> None:
        """Close the bot session and clean up resources."""
        if hasattr(self.bot, 'session') and self.bot.session:
            await self.bot.session.close()

    async def send_change_notification(self, account_id: str, case_id: str, changes: List[Change], total_changes: int, case_type: str = "", person_first: str = "", status: str = "") -> None:
        """Send formatted change notification to Telegram.
        
        Args:
            account_id: Account identifier
            case_id: Case identifier
            changes: List of detected changes
            total_changes: Total number of changes
            case_type: Type of case (optional)
            person_first: First name of person (optional)
            status: Case status code (optional)
        """
        # Build formatted message
        message = self._build_change_message(account_id, case_id, changes, total_changes, case_type, person_first, status)
        
        # Always store message for testing
        self._messages_sent.append({
            "type": "change",
            "account_id": account_id,
            "case_id": case_id,
            "message": message
        })
        
        # Send to Telegram - all authorized users
        target_users = get_authorized_telegram_users()
        if not target_users:
            target_users = [get_env("TELEGRAM_USER_ID", "1234567890")]
        
        from aiogram.enums import ParseMode
        
        for user_id in target_users:
            try:
                chat_id = _resolve_chat_id(user_id)
                
                logger.debug(f"Attempting to send message to chat_id: {chat_id} (type: {type(chat_id)})")
                await self.bot.send_message(chat_id=chat_id, text=message, parse_mode=ParseMode.HTML)
                logger.info(f"Change notification sent for {case_id}: {total_changes} changes to user {user_id}")
            except Exception as e:
                logger.error(f"Failed to send change notification to {user_id}: {e}")

    def send_change_notification_sync(self, account_id: str, case_id: str, changes: List[Change], total_changes: int, case_type: str = "", person_first: str = "", status: str = "") -> None:
        """Synchronous wrapper for send_change_notification for backward compatibility.

        Args:
            account_id: Account identifier
            case_id: Case identifier
            changes: List of detected changes
            total_changes: Total number of changes
            case_type: Type of case (optional)
            person_first: First name of person (optional)
            status: Case status code (optional)
        """
        import asyncio
        telegram_success = True
        try:
            asyncio.run(self.send_change_notification(account_id, case_id, changes, total_changes, case_type, person_first, status))
        except Exception as e:
            logger.error(f"Failed to send change notification (sync): {e}")
            telegram_success = False

        # Send email when enabled - either as fallback (Telegram failed) or always (alternative mode)
        if self.email_enabled and self.email_notifier:
            # If EMAIL_ENABLED=true, always send email. If Telegram failed, always send fallback.
            # Current behavior: always send email when enabled (not just fallback)
            self.email_notifier.send_change_notification(
                account_id=account_id,
                case_id=case_id,
                case_type=case_type,
                person_first=person_first,
                changes=[{"type": str(c.type), "old_value": c.old_value, "new_value": c.new_value, "description": c.description} for c in changes],
                status=status
            )
            if not telegram_success:
                logger.info(f"Email fallback sent for case {case_id}")
            else:
                logger.info(f"Email notification sent for case {case_id}")

    async def send_error_notification(self, account_id: str, case_id: str, error: Exception, error_type: str) -> None:
        """Send formatted error notification to Telegram.
        
        Args:
            account_id: Account identifier
            case_id: Case identifier
            error: Exception that occurred
            error_type: Type of error
        """
        # Build error message
        message = self._build_error_message(account_id, case_id, error, error_type)
        
        # Store message for testing
        self._messages_sent.append({
            "type": "error",
            "account_id": account_id,
            "case_id": case_id,
            "message": message
        })
        
        # Send to Telegram - all authorized users
        target_users = get_authorized_telegram_users()
        if not target_users:
            target_users = [get_env("TELEGRAM_USER_ID", "1234567890")]
        
        for user_id in target_users:
            try:
                chat_id = _resolve_chat_id(user_id)
               
                logger.debug(f"Attempting to send message to chat_id: {chat_id} (type: {type(chat_id)})")
                await self.bot.send_message(chat_id=chat_id, text=message)
                logger.info(f"Error notification sent for {case_id}: {error_type} to user {user_id}")
            except Exception as e:
                logger.error(f"Failed to send error notification to {user_id}: {e}")
        
        self._send_error_fallback_email(account_id, case_id, str(error), error_type)

    def send_error_notification_sync(self, account_id: str, case_id: str, error: Exception, error_type: str) -> None:
        """Synchronous wrapper for send_error_notification for backward compatibility.
        
        Args:
            account_id: Account identifier
            case_id: Case identifier
            error: Exception that occurred
            error_type: Type of error
        """
        import asyncio
        telegram_success = True
        try:
            asyncio.run(self.send_error_notification(account_id, case_id, error, error_type))
        except Exception as e:
            logger.error(f"Failed to send error notification (sync): {e}")
            telegram_success = False

        if self.email_enabled and self.email_notifier:
            self._send_error_fallback_email(account_id, case_id, str(error), error_type)
            if not telegram_success:
                logger.info(f"Error email fallback sent for case {case_id}")
            else:
                logger.info(f"Error email notification sent for case {case_id}")

    def send_access_notice(self) -> None:
        """Send the localized access notice over the enabled channels.

        Sends to all authorized Telegram users; additionally sends an email
        when email notifications are enabled.
        """
        text = _tn(
            'Notification.AccessNotice',
            "Something is wrong with accessing the Inpol resource, please try in 10 minutes again",
        )
        message = _append_donation_footer(text)

        # Store message for testing
        self._messages_sent.append({
            "type": "access_notice",
            "message": message
        })

        # Send to Telegram - all authorized users
        target_users = get_authorized_telegram_users()
        if not target_users:
            target_users = [get_env("TELEGRAM_USER_ID", "1234567890")]

        from aiogram.enums import ParseMode
        import asyncio

        results = []
        for user_id in target_users:
            try:
                chat_id = _resolve_chat_id(user_id)
                results.append((user_id, chat_id, None))
            except Exception as e:
                results.append((user_id, None, e))

        if not isinstance(self.bot, MockBot):
            async def _send_all():
                for user_id, chat_id, err in results:
                    if err:
                        logger.error(f"Failed to send to {user_id}: {err}")
                        continue
                    try:
                        await self.bot.send_message(chat_id=chat_id, text=message, parse_mode=ParseMode.HTML)
                        logger.info(f"Access notice sent to user {user_id}")
                    except Exception as e:
                        logger.error(f"Failed to send access notice to {user_id}: {e}")

            asyncio.run(_send_all())
        else:
            for user_id, chat_id, err in results:
                if err:
                    logger.error(f"Failed to send to {user_id}: {err}")
                    continue
                try:
                    self.bot.send_message(chat_id=chat_id, text=message, parse_mode="HTML")
                    logger.info(f"Access notice sent to user {user_id}")
                except Exception as e:
                    logger.error(f"Failed to send access notice to {user_id}: {e}")

        # Send email when enabled
        if self.email_enabled and self.email_notifier:
            self.email_notifier.send_access_notice(text)

    def _build_change_message(self, account_id: str, case_id: str, changes: List[Change], total_changes: int, case_type: str = "", person_first: str = "", status: str = "") -> str:
        """Build HTML change notification message.

        Format uses HTML tags for Telegram compatibility.

        Args:
            account_id: Account identifier
            case_id: Case identifier
            changes: List of detected changes
            total_changes: Total number of changes
            case_type: Type of case (optional)
            person_first: First name of person (optional)
            status: Case status code (optional)

        Returns:
            Formatted HTML message string
        """
        # Congratulations on decision: if any STATUS change targets 10/11/12
        decision_ids = ('10', '11', '12')
        has_decision = any(
            change.type == ChangeType.STATUS and change.new_value in decision_ids
            for change in changes
        )
        if has_decision:
            congrats = _tn(
                "Notification.Congratulations",
                "Congratulations!!! you have got a decision!",
            )
            message = congrats + "\n\n"
        else:
            message = ""

        def format_dt(value):
            if not value:
                return ""
            if isinstance(value, datetime):
                return value.strftime(get_datetime_format())
            return str(value)
        
        case_type_html = f"<b>{case_type}</b>" if case_type else ""
        person_html = f"<b>{person_first}</b>" if person_first else ""
        
        header_parts = [f"[{case_id}]"]
        if case_type_html:
            header_parts.append(case_type_html)
        if person_html:
            header_parts.append(person_html)
        header = " / ".join(header_parts)

        if not message:
            message = f"{header} Changes Detected in {account_id} account\n"
        message += f"-----------------------------------\n"
        message += f"Summary: {total_changes} change(s)\n\n"
        message += f"Case Details:\n"

        if not changes:
            message += f"  (no changes)\n"
        for change in changes:
            if change.type == ChangeType.STATUS:
                message += f"  * Status: {change.old_value} -> {change.new_value}\n"
            elif change.type == ChangeType.NEW_DOCUMENT:
                message += f"  * New document: {change.new_value}\n"
            elif change.type == ChangeType.UPDATED_AT_CHANGE:
                old_val = format_dt(change.old_value)
                new_val = format_dt(change.new_value)
                message += f"  * Date change: {old_val} -> {new_val}\n"
            elif change.type == ChangeType.QUESTION_COUNT_CHANGE:
                message += f"  * {change.description}\n"
            elif change.type == ChangeType.NEW_QUESTION_DETAIL:
                message += f"  * {change.description}\n"
            elif change.type == ChangeType.QUESTION_ASKED:
                message += f"  * {change.description}\n"
            elif change.type == ChangeType.QUESTION_ANSWERED:
                message += f"  * {change.description}\n"
            else:
                message += f"  * {change.description}\n"

        message += f"\nCase ID: {case_id}\n"

        return _append_donation_footer(message)

    def _build_telegram_messages(self, cases: List[CaseInfo]) -> List[str]:
        """Build Telegram-safe messages without splitting individual changes."""
        if not cases:
            return []

        messages = []
        current = _notification_intro(cases)
        current_section = "summary"
        current_has_content = False

        def finish_current():
            nonlocal current, current_section, current_has_content
            if current and current_has_content:
                messages.append(current)
            current = ""
            current_has_content = False

        def check_hard_limit(message: str, component: str) -> None:
            length = _telegram_text_length(message)
            if length > TELEGRAM_MESSAGE_MAX:
                raise ValueError(
                    f"Telegram {component} requires {length} characters; "
                    f"the maximum is {TELEGRAM_MESSAGE_MAX}."
                )

        for case in cases:
            entry = _case_summary_entry(case)
            candidate = current + entry
            if _telegram_text_length(candidate) <= TELEGRAM_MESSAGE_TARGET:
                current = candidate
                current_has_content = True
                continue

            if current_has_content:
                finish_current()
                current = "Summary:\n" + entry
            else:
                current += entry
            current_section = "summary"
            current_has_content = True
            check_hard_limit(current, "summary entry")

        details_heading = (
            "\nCase Details:\n"
            if current_section == "summary" and current_has_content
            else "Case Details:\n"
        )
        candidate = current + details_heading
        if _telegram_text_length(candidate) <= TELEGRAM_MESSAGE_TARGET:
            current = candidate
        else:
            finish_current()
            current = "Case Details:\n"
        current_section = "details"

        for case in cases:
            prefix, change_lines = _case_detail_components(case)
            case_block = prefix + "".join(change_lines) + "\n"
            candidate = current + case_block
            if _telegram_text_length(candidate) <= TELEGRAM_MESSAGE_TARGET:
                current = candidate
                current_has_content = True
                continue

            standalone = "Case Details:\n" + case_block
            standalone_length = _telegram_text_length(standalone)
            if standalone_length <= TELEGRAM_MESSAGE_TARGET:
                finish_current()
                current = standalone
                current_section = "details"
                current_has_content = True
                continue

            if not change_lines:
                check_hard_limit(standalone, "indivisible case details")
                finish_current()
                current = standalone
                current_section = "details"
                current_has_content = True
                continue

            repeated_heading = "Case Details:\n" + prefix
            check_hard_limit(repeated_heading, "case details heading")
            first_change = change_lines[0]
            candidate = current + prefix + first_change
            if _telegram_text_length(candidate) <= TELEGRAM_MESSAGE_TARGET:
                current = candidate
                current_has_content = True
            else:
                if current_has_content:
                    finish_current()
                current = repeated_heading
                current_section = "details"
                candidate = current + first_change
                check_hard_limit(candidate, "individual change")
                current = candidate
                current_has_content = True

            for change_line in change_lines[1:]:
                candidate = current + change_line
                if _telegram_text_length(candidate) <= TELEGRAM_MESSAGE_TARGET:
                    current = candidate
                    current_has_content = True
                    continue

                if current_has_content:
                    finish_current()
                    current = repeated_heading
                    current_section = "details"

                candidate = current + change_line
                check_hard_limit(candidate, "individual change")
                current = candidate
                current_has_content = True

            if _telegram_text_length(current + "\n") <= TELEGRAM_MESSAGE_TARGET:
                current += "\n"

        footer = _get_donation_footer()
        candidate = current + footer
        if _telegram_text_length(candidate) <= TELEGRAM_MESSAGE_TARGET:
            current = candidate
        else:
            finish_current()
            footer = footer.lstrip("\n")
            check_hard_limit(footer, "donation footer")
            current = footer

        if current:
            messages.append(current)
        return messages

    def _build_single_message(
        self, cases: List[CaseInfo], include_donation_footer: bool = True
    ) -> str:
        """Build a single combined notification message for all cases.

        Args:
            cases: List of CaseInfo objects

        Returns:
            Formatted message string
        """
        message = _notification_intro(cases)
        for case in cases:
            message += _case_summary_entry(case)

        message += "\nCase Details:\n"
        for case in cases:
            prefix, change_lines = _case_detail_components(case)
            message += prefix + "".join(change_lines) + "\n"

        if include_donation_footer:
            return _append_donation_footer(message)
        return message

    def _build_error_message(self, account_id: str, case_id: str, error: Exception, error_type: str) -> str:
        """Build plain text error notification message.

        Args:
            account_id: Account identifier
            case_id: Case identifier
            error: Exception that occurred
            error_type: Type of error

        Returns:
            Formatted plain text error message string
        """
        message = f"[{case_id}] {_tn('Cases.Title', 'Check Failed')}\n"
        message += f"-----------------------------------\n"
        message += f"{_tn('Errors.Label', 'Error')}: {error_type}: {str(error)}\n"
        message += f"Time: {datetime.utcnow().isoformat()}\n"
        message += f"{_tn('Cases.Signature', 'Case ID')}: {case_id}"

        return _append_donation_footer(message)

    def _send_fallback_email(self, cases: List[CaseInfo], error: str = "") -> None:
        """Send email fallback when Telegram fails.

        Args:
            cases: List of CaseInfo objects
            error: Error message if Telegram failed
        """
        if not self.email_enabled or not self.email_notifier:
            return

        for case in cases:
            changes_dicts = [
                {"type": str(c.type), "old_value": c.old_value, "new_value": c.new_value, "description": c.description}
                for c in case.changes
            ]
            self.email_notifier.send_change_notification(
                account_id=case.account_id,
                case_id=case.case_id,
                case_type=case.case_type,
                person_first=case.person_first,
                changes=changes_dicts,
                status=case.status
            )
        logger.info(f"Email fallback sent for {len(cases)} cases")

    def _send_error_fallback_email(
        self, account_id: str, case_id: str, error_message: str, error_type: str
    ) -> None:
        """Send email fallback when Telegram error notification fails.

        Args:
            account_id: Account identifier
            case_id: Case identifier
            error_message: Error message
            error_type: Type of error
        """
        if not self.email_enabled or not self.email_notifier:
            return

        self.email_notifier.send_error_notification(
            account_id=account_id,
            case_id=case_id,
            error_message=error_message,
            error_type=error_type,
        )
        logger.info(f"Error email fallback sent for case {case_id}")
