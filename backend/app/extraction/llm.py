"""Foundry LLM via the OpenAI-compatible Responses API with strict structured output."""
import json

from .http import request


def structured(settings, *, instructions: str, content: list, schema: dict, name: str = 'result',
               model: str | None = None) -> tuple[dict, dict]:
    """`content`: list of input parts (input_text / input_image). Returns (parsed_json, usage)."""
    if not settings.llm_endpoint or not settings.llm_api_key:
        raise RuntimeError('LLM_ENDPOINT / LLM_API_KEY not configured')
    model = model or settings.llm_model
    body = {
        'model': model,
        'instructions': instructions,
        'input': [{'role': 'user', 'content': content}],
        'text': {'format': {'type': 'json_schema', 'name': name, 'strict': True, 'schema': schema}},
    }
    if settings.llm_reasoning_effort:
        body['reasoning'] = {'effort': settings.llm_reasoning_effort}
    headers = {'Content-Type': 'application/json', 'api-key': settings.llm_api_key}
    _, _, res = request('POST', settings.llm_endpoint, headers=headers, body=body)
    text = next(c['text'] for o in res['output'] if o.get('type') == 'message'
                for c in o['content'] if c.get('type') == 'output_text')
    u = res.get('usage') or {}
    usage = {
        'model': model,
        'input_tokens': u.get('input_tokens', 0),
        'cached_input_tokens': (u.get('input_tokens_details') or {}).get('cached_tokens', 0),
        'output_tokens': u.get('output_tokens', 0),
        'reasoning_tokens': (u.get('output_tokens_details') or {}).get('reasoning_tokens', 0),
    }
    return json.loads(text), usage


def respond(settings, *, instructions: str, input: list, tools: list, model: str | None = None) -> dict:
    """One Responses API turn with function tools; returns the raw response (`output` items, `usage`)."""
    if not settings.llm_endpoint or not settings.llm_api_key:
        raise RuntimeError('LLM_ENDPOINT / LLM_API_KEY not configured')
    body = {'model': model or settings.llm_model, 'instructions': instructions, 'input': input, 'tools': tools,
            'parallel_tool_calls': True}
    if settings.llm_reasoning_effort:
        body['reasoning'] = {'effort': settings.llm_reasoning_effort}
    headers = {'Content-Type': 'application/json', 'api-key': settings.llm_api_key}
    _, _, res = request('POST', settings.llm_endpoint, headers=headers, body=body)
    return res
