"""A trusted organizer can name one independently verified, already running peer."""
from contextlib import ExitStack
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from service_binding import ProcessPin, ServiceOwner


class ParallelPeer(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True, hide_input_in_errors=True)
    application: ServiceOwner
    service: ServiceOwner
    profile_directory: str
    profile_variable: str = Field(pattern=r"^[a-zA-Z_][a-zA-Z0-9_]{0,80}$")


def _directory(value):
    path = Path(value)
    if not path.is_absolute() or len(path.drive) != 2 or not path.drive.endswith(":"):
        raise ValueError("Expected a local profile directory")
    resolved = path.resolve(strict=True)
    if len(resolved.drive) != 2 or not resolved.is_dir():
        raise ValueError("Expected a local profile directory")
    stat = resolved.stat()
    if not stat.st_ino:
        raise ValueError("Missing profile identity")
    return resolved, (stat.st_dev, stat.st_ino)


class PeerWatch:
    """Keep both original identities. Do not look up or connect to the peer's service."""

    def __init__(self, spec):
        peer = spec.verified_parallel_peer
        self.paths = (peer.profile_directory, spec.environment[peer.profile_variable])
        self.profiles = self._profiles()
        self.refused = False
        with ExitStack() as stack:
            self.application = ProcessPin(peer.application)
            stack.callback(self.application.close)
            self.service = ProcessPin(peer.service)
            stack.callback(self.service.close)
            self.stack = stack.pop_all()

    def _profiles(self):
        existing, test = map(_directory, self.paths)
        if (existing[1] == test[1] or existing[0].is_relative_to(test[0])
                or test[0].is_relative_to(existing[0])):
            raise ValueError("Profile directories must be separate")
        return existing, test

    def intact(self):
        if self.refused:
            return False
        try:
            if self.application.alive() and self.service.alive() and self._profiles() == self.profiles:
                return not self.refused
        except (OSError, ValueError, RuntimeError):
            pass
        # A later restoration of the same path must not reinstate this ticket.
        self.refused = True
        return False

    def close(self):
        self.stack.close()
