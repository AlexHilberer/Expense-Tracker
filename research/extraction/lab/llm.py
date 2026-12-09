"""Foundry LLM via the OpenAI-compatible Responses API with strict structured output. Cached."""
import json

from . import cache
from .http import request


def structured(settings, *, instructions: str, content: list, schema: dict, name: str = 'receipt',
               model: str | None = None) -> tuple[dict, dict]:
    """Call the Responses API. `content` is a list of input parts (input_text / input_image).
    Returns (parsed_json, usage)."""
    model = model or settings.llm_model
    body = {
        'model': model,
        'instructions': instructions,
        'input': [{'role': 'user', 'content': content}],
        'text': {'format': {'type': 'json_schema', 'name': name, 'strict': True, 'schema': schema}},
    }
    if settings.llm_reasoning_effort:
        body['reasoning'] = {'effort': settings.llm_reasoning_effort}
    key = cache.make_key('llm', body)
    if (hit := cache.get('llm', key)) is not None:
        return hit['parsed'], {**hit['usage'], 'cached': True}
    headers = {'Content-Type': 'application/json', 'api-key': settings.llm_key}
    _, _, res = request('POST', settings.llm_endpoint, headers=headers, body=body)
    text = next(c['text'] for o in res['output'] if o.get('type') == 'message'
                for c in o['content'] if c.get('type') == 'output_text')
    parsed = json.loads(text)
    u = res.get('usage') or {}
    usage = {
        'model': model,
        'input_tokens': u.get('input_tokens', 0),
        'cached_input_tokens': (u.get('input_tokens_details') or {}).get('cached_tokens', 0),
        'output_tokens': u.get('output_tokens', 0),
        'reasoning_tokens': (u.get('output_tokens_details') or {}).get('reasoning_tokens', 0),
    }
    cache.put('llm', key, {'parsed': parsed, 'usage': usage})
    return parsed, usage
