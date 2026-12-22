"""
Background status polling.

Architecture:
  - StatusWorker lives in the main thread and owns a QTimer.
  - Each tick launches a _StatusRunnable on the global QThreadPool.
  - The runnable emits a pyqtSignal back to the main thread via Qt's
    queued connection – no manual mutex needed.
  - UI is never blocked: subprocess.run() happens off the main thread.
"""

import logging

from PyQt6.QtCore import (
    QObject,
    QRunnable,
    QThread,
    QThreadPool,
    QTimer,
    pyqtSignal,
    pyqtSlot,
)

from .cli import AdGuardCLI, StatusResult

logger = logging.getLogger(__name__)


def safe_call(fn, *args):
    """Run an (ok, msg)-returning CLI call inside a thread.

    An unhandled exception in QThread.run() aborts the whole process
    (PyQt calls qFatal), so turn it into a failed result instead.
    """
    try:
        return fn(*args)
    except Exception as exc:
        logger.exception("CLI call failed")
        return False, str(exc)


def safe_result(fn, result_cls, **kwargs):
    """Like safe_call for list loaders that return a result object with .error."""
    try:
        return fn(**kwargs)
    except Exception as exc:
        logger.exception("CLI list call failed")
        return result_cls(error=str(exc))


class FnWorker(QThread):
    """Runs an (ok, msg)-returning call off the GUI thread; emits done(ok, msg).

    The caller keeps a reference until `finished`: a QThread collected while
    running aborts the process.
    """

    done = pyqtSignal(bool, str)

    def __init__(self, fn) -> None:
        super().__init__()
        self._fn = fn

    def run(self) -> None:
        self.done.emit(*safe_call(self._fn))


class ResultWorker(QThread):
    """Like FnWorker, for a call that returns one object; emits done(result).

    fn must be wrapped in safe_call/safe_result: an exception leaving
    QThread.run() aborts the process.
    """

    done = pyqtSignal(object)

    def __init__(self, fn) -> None:
        super().__init__()
        self._fn = fn

    def run(self) -> None:
        self.done.emit(self._fn())


class _Signals(QObject):
    result = pyqtSignal(object)  # StatusResult

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)


class _StatusRunnable(QRunnable):
    def __init__(self, cli: AdGuardCLI, signals: "_Signals") -> None:
        super().__init__()
        self.cli = cli
        self.signals = signals
        self.setAutoDelete(True)

    @pyqtSlot()
    def run(self) -> None:
        try:
            result = self.cli.get_status()
        except Exception as exc:  # safety net – should never happen
            logger.exception("Unexpected error in status runnable: %s", exc)
            from .cli import AdGuardStatus
            result = StatusResult(AdGuardStatus.ERROR, str(exc))
        self.signals.result.emit(result)


class StatusWorker(QObject):
    """
    Polls adguard-cli status periodically without blocking the main thread.

    Signals:
        status_updated(StatusResult)  – emitted after each status check
    """

    status_updated = pyqtSignal(object)  # StatusResult

    def __init__(self, cli: AdGuardCLI, interval_seconds: int = 30) -> None:
        super().__init__()
        self.cli = cli
        self._interval = max(5, interval_seconds)
        self._pool = QThreadPool.globalInstance()
        # One long-lived signals object owned by this worker: a per-poll one
        # can be garbage collected while its result is still in flight.
        self._signals = _Signals(self)
        self._signals.result.connect(self._on_result)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._enqueue)
        self._running = False
        self._pending = False  # guard against overlapping checks
        self._stale = False    # the pending check predates a refresh() request

    # ── Public API ─────────────────────────────────────────────────────────

    def start(self) -> None:
        self._running = True
        self._enqueue()                         # immediate first check
        self._timer.start(self._interval * 1000)
        logger.debug("StatusWorker started, interval=%ds", self._interval)

    def stop(self) -> None:
        self._running = False
        self._timer.stop()
        logger.debug("StatusWorker stopped")

    def refresh(self) -> None:
        """Force an immediate out-of-band status check."""
        logger.debug("Manual refresh requested")
        # A check already running may predate what the caller just changed.
        if self._pending:
            self._stale = True
        self._enqueue()

    def set_interval(self, seconds: int) -> None:
        self._interval = max(5, seconds)
        if self._running:
            self._timer.start(self._interval * 1000)
        logger.debug("Polling interval updated to %ds", self._interval)

    # ── Internal ───────────────────────────────────────────────────────────

    def _enqueue(self) -> None:
        if self._pending:
            logger.debug("Status check already pending, skipping")
            return
        self._pending = True
        self._pool.start(_StatusRunnable(self.cli, self._signals))

    def _on_result(self, result) -> None:
        self._pending = False
        if self._stale:
            self._stale = False
            if self._running:
                self._enqueue()
            return
        self.status_updated.emit(result)
