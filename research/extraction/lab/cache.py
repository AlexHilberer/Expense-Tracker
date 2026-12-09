"""Disk cache for API responses, keyed by content hash.

Re-running experiments must not burn the DocInt F0 quota (500 pages/month) or LLM tokens.
The cache lives in research/extraction/.cache/ (gitignored; it contains receipt data).
"""
import hashlib
import json
from pathlib import Path

CACHE_DIR = Path(__file__).resolve().parent.parent / '.cache'
ENABLED = True


def file_sha256(path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def make_key(*parts) -> str:
    return hashlib.sha256(json.dumps(parts, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def get(namespace: str, key: str):
    p = CACHE_DIR / namespace / f'{key}.json'
    if ENABLED and p.is_file():
        return json.loads(p.read_text(encoding='utf-8'))
    return None


def put(namespace: str, key: str, value) -> None:
    p = CACHE_DIR / namespace / f'{key}.json'
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(value, ensure_ascii=False), encoding='utf-8')
