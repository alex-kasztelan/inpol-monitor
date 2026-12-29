"""Orchestrator for Inpol Monitor.

Coordinates the complete check cycle:
1. Authenticate to Inpol portal
2. Fetch current data for all cases
3. Compare with previous snapshots
4. Detect changes and send notifications
5. Save new snapshots
"""

import logging
import sys
import os
import json
from datetime import datetime, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from dotenv import load_dotenv

from src.config import load_credentials, get_sync_window
from src.auth import authenticate_account
from src.session_manager import SessionManager
from src.scraper import InpolScraper
from src.storage import SnapshotRepository
from src.notifier import TelegramNotifier
from src.detector import detect_all_changes

logger = logging.getLogger(__name__)

_CHECKPOINT_KEY = "checkpoint.v1"
_RUNS_KEY = "runs"


def _sync_window_elapsed(storage) -> bool:
    """Check whether the session sync window has elapsed.

    Returns True when there is no stored checkpoint (first run) or when
    enough time has passed since it was stored.
    """
    raw = storage.get_meta(_CHECKPOINT_KEY)
    if not raw:
        return True
    try:
        last = datetime.fromisoformat(raw)
    except ValueError:
        return True
    if last.tzinfo is None:
        last = last.replace(tzinfo=timezone.utc)
    elapsed = (datetime.now(timezone.utc) - last).total_seconds()
    return elapsed >= get_sync_window()


def _increment_run_count(storage) -> None:
    """Increment the persisted orchestrator run counter.

    Args:
        storage: Repository exposing get_meta/set_meta
    """
    raw = storage.get_meta(_RUNS_KEY)
    try:
        count = int(raw) if raw is not None else 0
    except (TypeError, ValueError):
        count = 0
    storage.set_meta(_RUNS_KEY, str(count + 1))


def _update_version_file() -> None:
    """Persist the current git short commit hash to data/version.txt.

    Keeps the deployed application version in sync with the source tree on
    every successful orchestrator run.  Falls back gracefully when git isn't
    available or the repository has no short hash (e.g. a fresh clone or
    detached HEAD).  The resulting ``data/version.txt`` is then read by
    ``src/web/__init__.py`` and displayed in the footer via
    ``{{ version }}``.
    """
    try:
        import subprocess
        rev = subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"], cwd=os.getcwd()
        ).decode().strip()
        if rev:
            os.makedirs("data", exist_ok=True)
            with open("data/version.txt", "w") as f:
                f.write(rev)
    except Exception:
        # git unavailable or no short hash — keep existing version file
        # so the footer does not disappear on a fresh clone
        pass


def run_check():
    """Run a complete monitoring check cycle.

    Returns:
        Dictionary mapping account names to lists of changes
    """
    load_dotenv()

    # Get credentials
    credentials = load_credentials()
    if not credentials:
        logger.error("No credentials found")
        return None

    # Setup logging
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    )

    logger.info("Starting Inpol Monitor check cycle")

    # Initialize storage and notifier with real credentials from .env
    storage = SnapshotRepository(os.getenv("DATABASE_PATH", "data/snapshots.db"))
    telegram_token = os.getenv("TELEGRAM_BOT_TOKEN", "test:token")
    notifier = TelegramNotifier(telegram_token)

    # Session sync window: skip the whole cycle (including authentication)
    # while the window since the last successful session start has not elapsed
    if not _sync_window_elapsed(storage):
        logger.warning("Session sync window has not elapsed, skipping check cycle")
        notifier.send_access_notice()

        import asyncio
        try:
            asyncio.run(notifier.close())
        except Exception as e:
            logger.warning(f"Failed to close bot session: {e}")

        return {}

    account_names = list(credentials.keys())
    
    account_case_ids = {}
    for account_name in account_names:
        account_case_ids[account_name] = credentials.get(account_name, {}).get("case_ids", [])

    logger.info(f"Accounts: {account_case_ids}")

    # Authenticate accounts (keep sessions open)
    logger.info("Authenticating accounts...")
    sessions = {}
    checkpoint_written = False
    for account_name in account_names:
        account_creds = credentials.get(account_name)
        if not account_creds:
            continue
        case_ids = account_case_ids.get(account_name, [])
        if not case_ids:
            continue

        session = authenticate_account(account_name, account_creds)
        if session and session.logged_in:
            sessions[account_name] = session
            # First successful session start resets the sync window;
            # remaining accounts in this run proceed without re-checking
            if not checkpoint_written:
                storage.set_meta(_CHECKPOINT_KEY, datetime.now(timezone.utc).isoformat())
                checkpoint_written = True
        else:
            logger.error(f"Failed to authenticate {account_name}")

    # Detect changes (notifier receives per-case callbacks during detection)
    logger.info("Detecting changes for all cases...")
    results = detect_all_changes(
        storage=storage,
        sessions=sessions,
        credentials=credentials,
        notifier=notifier
    )

    # Send combined notification for all cases
    notifier.send_all_notifications()

    # Close Telegram bot session
    import asyncio
    try:
        asyncio.run(notifier.close())
    except Exception as e:
        logger.warning(f"Failed to close bot session: {e}")

    # Cleanup
    for session in sessions.values():
        session.close()

    # Print summary
    for account, changes in results.items():
        if changes:
            logger.info(f"Account {account}: {len(changes)} change(s) detected")
        else:
            logger.info(f"Account {account}: No changes detected")

    # Increment the run counter for the next cycle
    _increment_run_count(storage)

    return results

    logger.info("Check cycle completed")

    return results


def main():
    """Main entry point for CLI."""
    try:
        results = run_check()

        # Print summary
        if results:
            for account, changes in results.items():
                if changes:
                    logger.info(f"Account {account}: {len(changes)} change(s) detected")
                else:
                    logger.info(f"Account {account}: No changes detected")

        return 0
    except Exception as e:
        logger.error(f"Check failed: {e}")
        # Send error notification with real credentials
        telegram_token = os.getenv("TELEGRAM_BOT_TOKEN", "test:token")
        notifier = TelegramNotifier(telegram_token)
        notifier.on_error("unknown", "unknown", e, "SYSTEM_ERROR")
        return 1


if __name__ == "__main__":
    sys.exit(main())
