"""One writer at a time. Ids (audit, adjustment, payroll) are computed from a read before
the save, so two simultaneous app windows could collide. The app holds this lock file
while it is open."""
import os
from datetime import datetime
from pathlib import Path


class WriterBusy(Exception):
    """Another copy of the app already has the database open."""


class WriterLock:
    def __init__(self, workbook_path: Path) -> None:
        wb = Path(workbook_path)
        self.path = wb.with_name(wb.name + ".writer.lock")
        self._held = False

    def acquire(self) -> None:
        try:
            fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            raise WriterBusy(
                "Another copy of the payroll app is open. Close it first. If no other copy "
                f"is running, delete the file '{self.path.name}' and try again."
            ) from None
        with os.fdopen(fd, "w") as f:
            f.write(f"pid={os.getpid()} started={datetime.now().isoformat(timespec='seconds')}\n")
        self._held = True

    def release(self) -> None:
        if self._held:
            self.path.unlink(missing_ok=True)
            self._held = False

    def __enter__(self) -> "WriterLock":
        self.acquire()
        return self

    def __exit__(self, *exc) -> None:
        self.release()
