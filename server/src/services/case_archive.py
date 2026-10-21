"""Coordinated local archive writes, shared by publication and image enrichment."""
import asyncio
from contextlib import asynccontextmanager, contextmanager
import errno
import json
import os
from pathlib import Path
import re
import time
import uuid


class ArchiveBusy(RuntimeError):
    def __init__(self, kind: str = 'archive'):
        self.kind = kind
        super().__init__('Archive operation already active')


def atomic_write_bytes(path: Path, payload: bytes):
    """Install one complete file on the same volume; keep the original on failure."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(f'.{uuid.uuid4().hex}.tmp')
    try:
        with temporary.open('xb') as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


class CaseArchive:
    def __init__(self, directory: Path):
        self.directory = Path(directory)

    def path(self, case_id: str) -> Path:
        if re.fullmatch(r'[A-Za-z0-9_-]{1,80}', case_id) is None:
            raise ValueError('Invalid case id')
        return self.directory / f'{case_id}.json'

    def read(self, case_id: str) -> dict | None:
        try:
            data = json.loads(self.path(case_id).read_bytes())
        except FileNotFoundError:
            return None
        if not isinstance(data, dict) or data.get('id') != case_id:
            raise ValueError('Archive identity mismatch')
        return data

    def write(self, case_id: str, data: dict):
        if data.get('id') != case_id:
            raise ValueError('Archive identity mismatch')
        atomic_write_bytes(self.path(case_id), json.dumps(data, ensure_ascii=False, indent=2).encode('utf-8'))

    def revision(self, case_id: str) -> tuple[int, int, int] | None:
        try:
            stat = self.path(case_id).stat()
            return stat.st_mtime_ns, stat.st_size, stat.st_ino
        except FileNotFoundError:
            return None

    def _acquire(self, case_id: str, kind: str):
        self.path(case_id)
        if kind not in {'archive', 'images'}:
            raise ValueError('Invalid archive lock kind')
        directory = self.directory / '.locks'
        directory.mkdir(parents=True, exist_ok=True)
        handle = (directory / f'{case_id}.{kind}.lock').open('a+b')
        try:
            if os.name == 'nt':
                import msvcrt
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            handle.close()
            if error.errno in {errno.EACCES, errno.EAGAIN, errno.EDEADLK}:
                raise ArchiveBusy(kind) from error
            raise
        return handle

    @contextmanager
    def try_lease(self, case_id: str, *, kind: str = 'archive'):
        # OS ownership releases on process exit. Do not unlink lock files while
        # another process may be waiting on the same file identity.
        handle = self._acquire(case_id, kind)
        try:
            yield
        finally:
            handle.close()

    @asynccontextmanager
    async def lease(self, case_id: str, *, timeout: float = 30):
        deadline = time.monotonic() + timeout
        while True:
            try:
                handle = self._acquire(case_id, 'archive')
                break
            except ArchiveBusy:
                if time.monotonic() >= deadline:
                    raise
                await asyncio.sleep(0.01)
        try:
            yield
        finally:
            handle.close()
