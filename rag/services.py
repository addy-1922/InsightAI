import json
import os
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen


SYSTEM_PROMPT = (
    "You are InsightAI, a careful research assistant. "
    "Answer the user's question using ONLY the supplied document context. "
    "If the context does not contain the answer, clearly say that the document "
    "does not provide enough information. Do not invent facts. "
    "Cite supporting material inline as [Source 1], [Source 2], matching "
    "the source labels in the document context. Be clear and concise."
)


def _format_context(context_chunks):
    return "\n\n".join(
        f"[Source {i + 1} | Chunk {item['chunk_index']} | Page {item.get('page_number') or 'N/A'}]\n{item['content']}"
        for i, item in enumerate(context_chunks)
    )


def _generate_with_ollama(question, context_chunks, model=None, history=None):
    base_url = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434").strip().rstrip("/")
    parsed = urlparse(base_url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise RuntimeError("OLLAMA_BASE_URL must be a valid http:// or https:// URL.")

    selected_model = model or os.getenv("OLLAMA_MODEL", "llama3.2:3b").strip()
    timeout = int(os.getenv("OLLAMA_TIMEOUT", "120"))

    context = _format_context(context_chunks)
    history_text = ""
    for item in (history or [])[-8:]:
        role = "USER" if item.role == "user" else "ASSISTANT"
        history_text += f"\n{role}: {(item.content or '')[:1200]}"

    prompt = (
        f"{SYSTEM_PROMPT}\n\n"
        f"DOCUMENT CONTEXT:\n{context}\n\n"
        f"RECENT CONVERSATION:\n{history_text or 'No previous messages.'}\n\n"
        f"USER QUESTION:\n{question}\n\n"
        f"ANSWER:"
    )

    payload = json.dumps({
        "model": selected_model,
        "prompt": prompt,
        "stream": False,
        "options": {"temperature": 0.2},
    }).encode("utf-8")

    request = Request(
        f"{base_url}/api/generate",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urlopen(request, timeout=timeout) as response:
            data = json.loads(response.read().decode("utf-8"))
        answer = (data.get("response") or "").strip()
        if not answer:
            raise RuntimeError("The language model returned an empty answer.")
        return answer
    except HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Ollama returned HTTP {exc.code}: {detail[:400]}") from exc
    except URLError as exc:
        raise RuntimeError(
            "Cannot connect to Ollama. Ensure Ollama is running and the configured model is pulled."
        ) from exc
    except TimeoutError as exc:
        raise RuntimeError(
            "Ollama request timed out. Try a smaller model or shorter context."
        ) from exc


def _generate_with_anthropic(question, context_chunks, model=None, history=None):
    from anthropic import Anthropic, APIError

    api_key = os.getenv("ANTHROPIC_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("ANTHROPIC_API_KEY is missing. Add it to your environment variables.")

    context = _format_context(context_chunks)
    messages = []
    for item in (history or [])[-8:]:
        role = "user" if item.role == "user" else "assistant"
        content = (item.content or "").strip()
        if content:
            messages.append({"role": role, "content": content[:4000]})

    messages.append({
        "role": "user",
        "content": f"DOCUMENT CONTEXT:\n{context}\n\nUSER QUESTION:\n{question}",
    })

    selected_model = model or os.getenv("ANTHROPIC_MODEL", "claude-sonnet-4-5-20250929")
    try:
        client = Anthropic(api_key=api_key, timeout=90.0, max_retries=2)
        response = client.messages.create(
            model=selected_model,
            max_tokens=1200,
            temperature=0.2,
            system=SYSTEM_PROMPT,
            messages=messages,
        )
        answer = "\n".join(
            block.text for block in response.content
            if getattr(block, "type", None) == "text"
        ).strip()
        if not answer:
            raise RuntimeError("Anthropic returned an empty answer.")
        return answer
    except APIError as exc:
        status_code = getattr(exc, "status_code", None)
        detail = getattr(exc, "message", "Request could not be completed.")
        raise RuntimeError(
            f"Anthropic API request failed ({status_code or 'connection error'}): {detail}"
        ) from exc


def generate_answer(question, context_chunks, model=None, history=None):
    provider = os.getenv("LLM_PROVIDER", "ollama").strip().lower()
    if provider == "anthropic":
        return _generate_with_anthropic(question, context_chunks, model=model, history=history)
    if provider == "ollama":
        return _generate_with_ollama(question, context_chunks, model=model, history=history)
    raise RuntimeError(f"Unsupported LLM_PROVIDER '{provider}'. Use 'ollama' or 'anthropic'.")
