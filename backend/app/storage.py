"""Image/PDF storage behind a small interface (local volume now; S3/Blob possible later)."""
import hashlib
from datetime import date
from pathlib import Path


class LocalStorage:
    def __init__(self, root: Path):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    def save(self, data: bytes, suffix: str) -> tuple[str, str]:
        """Content-addressed: returns (relative path, sha256)."""
        sha = hashlib.sha256(data).hexdigest()
        rel = Path(date.today().strftime('%Y/%m')) / f'{sha}{suffix.lower()}'
        target = self.root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.exists():
            target.write_bytes(data)
        return str(rel), sha

    def path(self, rel: str) -> Path:
        p = (self.root / rel).resolve()
        if self.root.resolve() not in p.parents:
            raise ValueError('path outside storage')
        return p
