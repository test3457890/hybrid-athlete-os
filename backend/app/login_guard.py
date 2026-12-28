"""Slow online password guessing for one server process.

Usernames are case-insensitive in the database, so attempts are counted per lowercased name.
While an account name is locked, every attempt is refused, including the correct password,
so a guesser cannot learn which attempt succeeded. A reverse proxy or shared store is still
needed to rate-limit by client and across several server processes.
"""
import threading
import time


class LoginGuard:
    def __init__(self, failures=5, window_seconds=15 * 60, max_names=10_000, clock=time.monotonic):
        self.failures = failures
        self.window = window_seconds
        self.max_names = max_names
        self.clock = clock
        self._attempts = {}
        self._lock = threading.Lock()

    def _recent(self, name, now):
        recent = [moment for moment in self._attempts.get(name, ()) if now - moment < self.window]
        if recent:
            self._attempts[name] = recent
        else:
            self._attempts.pop(name, None)
        return recent

    def retry_after(self, username):
        """Return seconds until the name may be tried again, or 0 when it is not locked."""
        name = username.lower()
        with self._lock:
            now = self.clock()
            recent = self._recent(name, now)
            if len(recent) < self.failures:
                return 0
            return max(1, int(recent[-self.failures] + self.window - now) + 1)

    def failure(self, username):
        name = username.lower()
        with self._lock:
            now = self.clock()
            if name not in self._attempts and len(self._attempts) >= self.max_names:
                for stale in [key for key, times in self._attempts.items() if now - times[-1] >= self.window]:
                    del self._attempts[stale]
                if len(self._attempts) >= self.max_names:
                    del self._attempts[next(iter(self._attempts))]
            self._attempts.setdefault(name, []).append(now)
            del self._attempts[name][:-self.failures]

    def success(self, username):
        with self._lock:
            self._attempts.pop(username.lower(), None)
