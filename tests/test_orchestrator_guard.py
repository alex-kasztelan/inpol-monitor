"""Tests for the pre-authentication sync-window guard (Phase 14)."""

import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

WINDOW = 120  # injected test window; the production default is never asserted


class FakeStorage:
    """In-memory stand-in for SnapshotRepository meta storage."""

    def __init__(self, events=None):
        self.store = {}
        self.events = events if events is not None else []

    def get_meta(self, key):
        return self.store.get(key)

    def set_meta(self, key, value):
        self.events.append(("set_meta", key))
        self.store[key] = value


class FakeNotifier:
    def __init__(self, *args, **kwargs):
        self.access_notices = 0
        self.all_sent = 0

    def send_access_notice(self):
        self.access_notices += 1

    def send_all_notifications(self):
        self.all_sent += 1

    async def close(self):
        pass


def _session(logged_in=True):
    return SimpleNamespace(logged_in=logged_in, close=lambda: None)


CREDS = {
    "acc1": {"case_ids": ["CASE-1"]},
    "acc2": {"case_ids": ["CASE-2"]},
}


def _run_check(storage, auth_side_effect=None, detect_side_effect=None, notifier_cls=None):
    """Run orchestrator.run_check() with heavy collaborators mocked."""
    import src.orchestrator as orch

    auth = patch.object(
        orch, "authenticate_account", side_effect=auth_side_effect
    )
    detect = patch.object(
        orch,
        "detect_all_changes",
        side_effect=detect_side_effect
        or (lambda storage, sessions, credentials, notifier: {}),
    )
    with patch.object(orch, "load_credentials", return_value=dict(CREDS)), \
         patch.object(orch, "SnapshotRepository", return_value=storage), \
         patch.object(orch, "TelegramNotifier", notifier_cls or FakeNotifier), \
         patch.object(orch, "get_sync_window", return_value=WINDOW), \
         auth as auth_mock, detect as detect_mock:
        result = orch.run_check()
    return result, auth_mock, detect_mock


def _notifier_instance():
    """Grab the FakeNotifier instance created inside the last _run_check."""
    raise NotImplementedError


class TestSyncWindowHelper:
    def test_env_override(self):
        with patch.dict(os.environ, {"APP_SYNC_WINDOW": "7"}, clear=True):
            from src.config import get_sync_window

            assert get_sync_window() == 7

    def test_invalid_env_falls_back(self):
        with patch.dict(os.environ, {"APP_SYNC_WINDOW": "banana"}, clear=True):
            from src.config import get_sync_window

            assert get_sync_window() > 0

    def test_no_env_falls_back(self):
        with patch.dict(os.environ, {}, clear=True):
            from src.config import get_sync_window

            assert get_sync_window() > 0


class TestMetaStorage:
    def test_set_get_overwrite_missing(self, tmp_path):
        from src.storage import SnapshotRepository

        repo = SnapshotRepository(str(tmp_path / "test.db"))
        assert repo.get_meta("k") is None
        repo.set_meta("k", "v1")
        assert repo.get_meta("k") == "v1"
        repo.set_meta("k", "v2")
        assert repo.get_meta("k") == "v2"


class TestGuard:
    def test_blocked_before_auth(self):
        storage = FakeStorage()
        storage.store["checkpoint.v1"] = (
            datetime.now(timezone.utc) - timedelta(seconds=60)
        ).isoformat()

        created = []

        def factory(*a, **kw):
            n = FakeNotifier()
            created.append(n)
            return n

        def forbidden_auth(*a, **kw):
            raise AssertionError("authenticate_account must not be called")

        result, auth_mock, detect_mock = _run_check(
            storage, auth_side_effect=forbidden_auth, notifier_cls=factory
        )
        assert result == {}
        auth_mock.assert_not_called()
        detect_mock.assert_not_called()
        assert created[0].access_notices == 1

    def test_window_elapsed_proceeds_and_writes_checkpoint(self):
        storage = FakeStorage()
        storage.store["checkpoint.v1"] = (
            datetime.now(timezone.utc) - timedelta(seconds=WINDOW + 600)
        ).isoformat()

        result, auth_mock, detect_mock = _run_check(
            storage,
            auth_side_effect=lambda name, creds: _session(True),
        )
        assert auth_mock.call_count == 2
        assert "checkpoint.v1" in storage.store

    def test_first_try_no_checkpoint_full_flow(self):
        storage = FakeStorage()  # empty: no DB checkpoint yet

        result, auth_mock, detect_mock = _run_check(
            storage,
            auth_side_effect=lambda name, creds: _session(True),
        )
        assert auth_mock.call_count == 2
        detect_mock.assert_called_once()
        assert "checkpoint.v1" in storage.store

    def test_first_try_no_db_file(self, tmp_path):
        """Real repository: DB created on open, full flow, checkpoint persisted."""
        from src.storage import SnapshotRepository

        db_path = tmp_path / "fresh" / "snapshots.db"
        db_path.parent.mkdir(parents=True)
        repo = SnapshotRepository(str(db_path))
        assert db_path.exists()
        assert repo.get_meta("checkpoint.v1") is None

        created = []

        def factory(*a, **kw):
            n = FakeNotifier()
            created.append(n)
            return n

        result, auth_mock, _ = _run_check(
            repo,
            auth_side_effect=lambda name, creds: _session(True),
            notifier_cls=factory,
        )
        assert auth_mock.call_count == 2
        assert repo.get_meta("checkpoint.v1") is not None

        # Immediate second run: blocked before any authentication
        auth_mock.reset_mock()
        result2, auth2, detect2 = _run_check(
            repo,
            auth_side_effect=lambda name, creds: _session(True),
            notifier_cls=factory,
        )
        assert result2 == {}
        auth2.assert_not_called()

    def test_multi_account_first_auth_resets_mid_run(self):
        """Checkpoint written after account #1, before account #2 authenticates."""
        events = []
        storage = FakeStorage(events=events)

        def auth(name, creds):
            events.append(("auth", name))
            return _session(True)

        _run_check(storage, auth_side_effect=auth)
        auth_events = [i for i, e in enumerate(events) if e[0] == "auth"]
        meta_events = [
            i for i, e in enumerate(events)
            if e == ("set_meta", "checkpoint.v1")
        ]
        assert len(auth_events) == 2  # both accounts authenticated in this run
        assert len(meta_events) == 1  # checkpoint written exactly once
        assert auth_events[0] < meta_events[0] < auth_events[1]

    def test_first_account_fails_second_succeeds_writes_checkpoint(self):
        storage = FakeStorage()

        def auth(name, creds):
            return _session(name == "acc2")

        _run_check(storage, auth_side_effect=auth)
        assert "checkpoint.v1" in storage.store

    def test_failed_auth_does_not_write_checkpoint(self):
        storage = FakeStorage()

        _run_check(
            storage,
            auth_side_effect=lambda name, creds: _session(False),
        )
        assert "checkpoint.v1" not in storage.store

    def test_scrape_failure_still_keeps_checkpoint(self):
        storage = FakeStorage()

        def boom(**kw):
            raise RuntimeError("scrape failed")

        with pytest.raises(RuntimeError):
            _run_check(
                storage,
                auth_side_effect=lambda name, creds: _session(True),
                detect_side_effect=lambda **kw: boom(**kw),
            )
        assert "checkpoint.v1" in storage.store

    def test_corrupt_checkpoint_proceeds(self):
        storage = FakeStorage()
        storage.store["checkpoint.v1"] = "not-a-timestamp"

        result, auth_mock, _ = _run_check(
            storage,
            auth_side_effect=lambda name, creds: _session(True),
        )
        assert auth_mock.call_count == 2


class TestAccessNoticeDispatch:
    def _make_notifier(self):
        with patch.dict(os.environ, {"EMAIL_ENABLED": "false"}, clear=True):
            from src.notifier import TelegramNotifier

            return TelegramNotifier("test:token", None)

    def test_telegram_only_when_email_disabled(self):
        import src.notifier as notifier_mod

        notifier = self._make_notifier()
        notifier.email_enabled = False
        notifier.email_notifier = None
        with patch.object(
            notifier_mod, "get_authorized_telegram_users", return_value=["42"]
        ):
            notifier.send_access_notice()
        assert len(notifier.bot._messages) == 1
        text = notifier.bot._messages[0]["text"]
        assert "Inpol" in text
        assert "buycoffee.to/inpol-monitor" in text  # donation footer appended
        assert notifier._messages_sent[-1]["type"] == "access_notice"

    def test_email_called_when_enabled(self):
        import src.notifier as notifier_mod

        notifier = self._make_notifier()
        sent = []
        fake_email = SimpleNamespace(
            send_access_notice=lambda text: sent.append(text)
        )
        notifier.email_enabled = True
        notifier.email_notifier = fake_email
        with patch.object(
            notifier_mod, "get_authorized_telegram_users", return_value=["42"]
        ):
            notifier.send_access_notice()
        assert len(sent) == 1
        assert "Inpol" in sent[0]


class TestEmailAccessNotice:
    def test_body_contains_text_and_donation_link(self):
        with patch.dict(os.environ, {}, clear=True):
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
            captured = {}

            def fake_send(subject, body):
                captured["subject"] = subject
                captured["body"] = body
                return True

            en._send_email = fake_send
            assert en.send_access_notice("access problem text") is True
            assert "access problem text" in captured["body"]
            assert "buycoffee.to/inpol-monitor" in captured["body"]


class TestAccessNoticeL10n:
    def test_key_present_in_all_languages(self):
        import json

        base = Path(__file__).resolve().parent.parent
        for lang in ("en", "pl", "ru", "ua"):
            data = json.loads((base / f"{lang}.json").read_text(encoding="utf-8-sig"))
            assert data["Notification"]["AccessNotice"].strip(), lang
