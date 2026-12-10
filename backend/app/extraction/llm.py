"""Foundry LLM via the OpenAI-compatible Responses API: strict structured output and function-tool turns."""
import json

from .http import request


def _post(settings, body: dict) -> dict:
    if not settings.llm_endpoint or not settings.llm_api_key:
        raise RuntimeError('LLM_ENDPOINT / LLM_API_KEY not configured')
    body = {'model': settings.llm_model, **body}
    if settings.llm_reasoning_effort:
        body['reasoning'] = {'effort': settings.llm_reasoning_effort}
    _, _, res = request('POST', settings.llm_endpoint, body=body,
                        headers={'Content-Type': 'application/json', 'api-key': settings.llm_api_key})
    return res


def output_text(output: list) -> str:
    """The model's text from the `output` items of a response."""
    return '\n'.join(c['text'] for o in output if o.get('type') == 'message'
                     for c in o.get('content', []) if c.get('type') == 'output_text').strip()


def structured(settings, *, instructions: str, content: list, schema: dict, name: str = 'result',
               model: str | None = None) -> tuple[dict, dict]:
    """`content`: list of input parts (input_text / input_image). Returns (parsed_json, usage)."""
    model = model or settings.llm_model
    res = _post(settings, {'model': model, 'instructions': instructions,
                           'input': [{'role': 'user', 'content': content}],
                           'text': {'format': {'type': 'json_schema', 'name': name, 'strict': True, 'schema': schema}}})
    u = res.get('usage') or {}
    usage = {
        'model': model,
        'input_tokens': u.get('input_tokens', 0),
        'cached_input_tokens': (u.get('input_tokens_details') or {}).get('cached_tokens', 0),
        'output_tokens': u.get('output_tokens', 0),
        'reasoning_tokens': (u.get('output_tokens_details') or {}).get('reasoning_tokens', 0),
    }
    return json.loads(output_text(res['output'])), usage


def respond(settings, *, instructions: str, input: list, tools: list, schema: dict | None = None,
            name: str = 'result') -> dict:
    """One Responses API turn with function tools (none = the model must answer); returns the raw response.
    With `schema` the final answer is strict JSON (`json.loads(output_text(res['output']))`)."""
    body = {'instructions': instructions, 'input': input}
    if tools:
        body |= {'tools': tools, 'parallel_tool_calls': True}
    if schema:
        body['text'] = {'format': {'type': 'json_schema', 'name': name, 'strict': True, 'schema': schema}}
    return _post(settings, body)
