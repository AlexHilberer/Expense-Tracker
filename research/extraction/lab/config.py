"""Settings from the project's .env (searched upwards from the working directory), overridable by real env vars."""
import os
import re
from dataclasses import dataclass
from pathlib import Path


def _find_env() -> Path | None:
    for d in [Path.cwd(), *Path.cwd().parents]:
        if (d / '.env').is_file():
            return d / '.env'
    return None


def _parse(path: Path) -> dict[str, str]:
    env = {}
    for raw in path.read_text(encoding='utf-8').splitlines():
        line = raw.strip()
        if not line or line.startswith('#') or '=' not in line:
            continue
        key, value = line.split('=', 1)
        value = re.split(r'\s+#', value, maxsplit=1)[0].strip().strip('"').strip("'")
        env[key.strip()] = value
    return env


@dataclass(frozen=True)
class Settings:
    docint_endpoint: str
    docint_key: str
    llm_endpoint: str          # Responses API URL, e.g. https://<res>.services.ai.azure.com/openai/v1/responses
    llm_key: str
    llm_model: str             # deployment name
    llm_reasoning_effort: str | None  # optional: low|medium|high (omitted from the request if unset)
    llm_fallback_model: str | None    # optional stronger model for second opinions

    @property
    def foundry_base(self) -> str:
        return self.llm_endpoint.split('/openai')[0]


def load(env_file: str | None = None) -> Settings:
    path = Path(env_file) if env_file else _find_env()
    env = _parse(path) if path else {}
    env.update({k: v for k, v in os.environ.items() if k in env or k.startswith(('AZURE_', 'LLM_'))})

    def need(k):
        if not env.get(k):
            raise SystemExit(f'missing setting {k} (.env: {path})')
        return env[k]

    return Settings(
        docint_endpoint=need('AZURE_DOCINT_ENDPOINT').rstrip('/'),
        docint_key=need('AZURE_DOCINT_KEY'),
        llm_endpoint=need('LLM_ENDPOINT'),
        llm_key=need('LLM_API_KEY'),
        llm_model=need('LLM_MODEL'),
        llm_reasoning_effort=env.get('LLM_REASONING_EFFORT') or None,
        llm_fallback_model=env.get('LLM_FALLBACK_MODEL') or None,
    )
