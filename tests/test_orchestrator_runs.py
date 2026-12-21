"""Tests for orchestrator run counter (Phase 16)."""

import os
import sys
from datetime import datetime, timezone, timedelta, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch, MagicMock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


class TestRunCounter:
    """Test the run counter increment logic."""

    def test_increment_run_count_first_time(self, tmp_path):
        """Test increment when no runs key exists yet."""
        from src.storage import SnapshotRepository

        db_path = tmp_path / "test.db"
        storage = SnapshotRepository(str(db_path))

        # Should start at 0
        assert storage.get_meta("runs") is None

        # First increment
        from src.orchestrator import _increment_run_count
        _increment_run_count(storage)
        assert storage.get_meta("runs") == "1"

        # Second increment
        _increment_run_count(storage)
        assert storage.get_meta("runs") == "2"

    def test_increment_run_count_corrupt_value(self, tmp_path):
        """Test increment handles corrupt/missing value gracefully."""
        from src.storage import SnapshotRepository

        db_path = tmp_path / "test.db"
        storage = SnapshotRepository(str(db_path))

        # Corrupt value
        storage.set_meta("runs", "not-a-number")

        from src.orchestrator import _increment_run_count
        _increment_run_count(storage)
        assert storage.get_meta("runs") == "1"

    def test_increment_run_count_preserves_other_keys(self, tmp_path):
        """Test that increment doesn't affect other meta keys."""
        from src.storage import SnapshotRepository

        db_path = tmp_path / "test.db"
        storage = SnapshotRepository(str(db_path))

        storage.set_meta("checkpoint.v1", "2024-01-01T00:00:00")

        from src.orchestrator import _increment_run_count
        _increment_run_count(storage)

        assert storage.get_meta("runs") == "1"
        assert storage.get_meta("checkpoint.v1") == "2024-01-01T00:00:00"


class TestOrchestratorRunCheck:
    """Integration test for run_check() run count increment."""

    def test_run_check_increments_counter(self, tmp_path):
        """run_check() should increment run count on successful completion."""
        from src.orchestrator import run_check

        db_path = tmp_path / "test.db"

        with patch.dict(os.environ, {"DATABASE_PATH": str(db_path)}, clear=True):
            with patch("src.orchestrator.load_credentials", return_value={"acc1": {"case_ids": ["C1"]}}), \
                 patch("src.orchestrator.authenticate_account", return_value=SimpleNamespace(logged_in=True, close=lambda: None)), \
                 patch("src.orchestrator.detect_all_changes", return_value={"acc1": []}), \
                 patch("src.orchestrator.TelegramNotifier") as mock_notifier_cls:

                mock_notifier = MagicMock()
                mock_notifier.send_all_notifications.return_value = None
                mock_notifier.close = MagicMock()
                mock_notifier_cls.return_value = mock_notifier

                # First run
                result = run_check()
                assert result == {"acc1": []}

                from src.storage import SnapshotRepository
                storage = SnapshotRepository(str(db_path))
                assert storage.get_meta("runs") == "1"

                # Second run - patch sync window to 1 second so aged checkpoint passes
                with patch("src.orchestrator.get_sync_window", return_value=1):
                    storage.set_meta(
                        "checkpoint.v1",
                        (datetime.now(timezone.utc) - timedelta(seconds=2)).isoformat(),
                    )
                    result = run_check()
                    assert storage.get_meta("runs") == "2"

    def test_run_check_blocked_path_does_not_increment(self, tmp_path):
        """Blocked path (sync window) should NOT increment run count."""
        from src.orchestrator import run_check

        db_path = tmp_path / "test.db"
        from src.storage import SnapshotRepository
        storage = SnapshotRepository(str(db_path))
        # Simulate a recent successful run
        storage.set_meta("checkpoint.v1", datetime.now(timezone.utc).isoformat())

        with patch.dict(os.environ, {"DATABASE_PATH": str(db_path)}, clear=True):
            with patch("src.orchestrator.load_credentials", return_value={"acc1": {"case_ids": ["C1"]}}), \
                 patch("src.orchestrator.authenticate_account", return_value=SimpleNamespace(logged_in=True, close=lambda: None)), \
                 patch("src.orchestrator.detect_all_changes", return_value={"acc1": []}), \
                 patch("src.orchestrator.TelegramNotifier") as mock_notifier_cls, \
                 patch("src.orchestrator.get_sync_window", return_value=3600):  # 1 hour window

                mock_notifier = MagicMock()
                mock_notifier.send_all_notifications.return_value = None
                mock_notifier.close = MagicMock()
                mock_notifier.send_access_notice = MagicMock()
                mock_notifier_cls.return_value = mock_notifier

                result = run_check()
                assert result == {}  # Blocked path returns empty dict

                # Run count should NOT have incremented (blocked)
                assert storage.get_meta("runs") is None  # Never set


class TestWebFooter:
    """Test the web footer rendering with run count."""

    def test_footer_renders_run_count(self):
        """Flask app should inject run_count into template context."""
        from src.web import create_app

        app = create_app()

        with app.test_client() as client:
            # Mock the storage to return a known run count
            with patch("src.storage.SnapshotRepository") as mock_storage_cls:
                mock_storage = MagicMock()
                mock_storage.get_meta.return_value = "42"
                mock_storage_cls.return_value = mock_storage

                # Need to recreate the app to pick up the patched storage
                app = create_app()
                with app.test_client() as c:
                    resp = c.get("/", follow_redirects=True)
                    assert resp.status_code == 200
                    assert b"Orchestrator runs:" in resp.data
                    assert b"42" in resp.data

    def test_footer_default_zero(self):
        """Footer shows 0 when no runs key in DB."""
        from src.web import create_app

        with patch("src.storage.SnapshotRepository") as mock_storage_cls:
            mock_storage = MagicMock()
            mock_storage.get_meta.return_value = None
            mock_storage_cls.return_value = mock_storage

            app = create_app()
            with app.test_client() as c:
                resp = c.get("/", follow_redirects=True)
                assert resp.status_code == 200
                assert b"Orchestrator runs:" in resp.data
                assert b"0" in resp.data


if __name__ == "__main__":
    pytest.main([__file__, "-v"])