"""Groq LLM wrapper with mock mode for eval/CI."""
import os
import time

MOCK_ENV = "GROQ_MOCK"
MODEL = "llama-3.3-70b-versatile"

_client = None


def _get_client():
    global _client
    if _client is None:
        from groq import Groq
        _client = Groq(api_key=os.environ["GROQ_API_KEY"])
    return _client


# Keys are substrings that UNIQUELY appear in each node's prompt.
# These must NOT appear in other prompts to avoid cross-matching.
_MOCK_FIXTURES: dict[str, str] = {
    # intake_node prompt: "Extract the following fields from this intake form text:"
    "extract the following fields": (
        '{"client_name": "Jane Doe", "incident_description": '
        '"Slip and fall at grocery store on wet floor, resulting in broken wrist."}'
    ),
    # verification_node prompt: "Review these submitted documents for a personal injury case:"
    "review these submitted documents": (
        '{"result": "passed", "notes": "All required documents present."}'
    ),
    # insurance_node prompt: "Draft a settlement demand letter for this personal injury case."
    "draft a settlement demand letter": (
        "Dear Claims Department,\n\n"
        "On behalf of our client Jane Doe, we hereby submit this demand for "
        "settlement in the amount of $75,000 for injuries sustained on 2024-01-15.\n\n"
        "Sincerely,\nCaseFlow Legal"
    ),
}

_DEFAULT_MOCK = '{"result": "ok", "notes": "Default mock response."}'


def call(
    prompt: str,
    system_prompt: str = "You are a legal intake assistant.",
    temperature: float = 0,
    max_retries: int = 3,
) -> str:
    if os.environ.get(MOCK_ENV, "false").lower() == "true":
        return _mock_response(prompt)

    client = _get_client()
    last_exc = None
    for attempt in range(max_retries):
        try:
            response = client.chat.completions.create(
                model=MODEL,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": prompt},
                ],
                temperature=temperature,
            )
            return response.choices[0].message.content
        except Exception as exc:
            last_exc = exc
            if "429" in str(exc) or "rate" in str(exc).lower():
                time.sleep(2 ** attempt)
            else:
                raise
    raise RuntimeError(f"Groq call failed after {max_retries} attempts: {last_exc}")


def _mock_response(prompt: str) -> str:
    prompt_lower = prompt.lower()
    for key, fixture in _MOCK_FIXTURES.items():
        if key in prompt_lower:
            return fixture
    return _DEFAULT_MOCK


def register_mock_fixture(key: str, response: str) -> None:
    """Register/override a fixture for a specific test scenario."""
    _MOCK_FIXTURES[key] = response
