import json
import os
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


def generate_answer(question, context_chunks, model=None, history=None):
    base_url = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/")
    model = model or os.getenv("OLLAMA_MODEL", "llama3.2:3b")

    context = "\n\n".join(
        f"[Source {i+1} | Chunk {item['chunk_index']} | Page {item.get('page_number') or 'N/A'}]\n{item['content']}"
        for i, item in enumerate(context_chunks)
    )
    history_text = ""
    for item in (history or [])[-8:]:
        role = "USER" if item.role == "user" else "ASSISTANT"
        history_text += f"\n{role}: {item.content[:1200]}"

    prompt = f"""You are InsightAI, a careful research assistant.
Answer the user's question using ONLY the supplied document context.
If the context does not contain the answer, say that the document does not provide enough information.
Do not invent facts. Cite supporting sources inline as [Source 1], [Source 2].
Be clear and concise.

DOCUMENT CONTEXT:
{context}

RECENT CONVERSATION:
{history_text or 'No previous messages.'}

USER QUESTION:
{question}

ANSWER:"""

    payload = json.dumps({
        "model": model,
        "prompt": prompt,
        "stream": False,
        "options": {"temperature": 0.2}
    }).encode("utf-8")
    request = Request(
        f"{base_url}/api/generate",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST"
    )
    try:
        with urlopen(request, timeout=180) as response:
            data = json.loads(response.read().decode("utf-8"))
        answer = data.get("response", "").strip()
        if not answer:
            raise RuntimeError("The language model returned an empty answer.")
        return answer
    except HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Ollama returned HTTP {exc.code}: {detail[:400]}")
    except URLError as exc:
        raise RuntimeError(
            "Cannot connect to Ollama. Start Ollama and pull the configured model "
            "(default: llama3.2:3b)."
        ) from exc
    except TimeoutError as exc:
        raise RuntimeError("Ollama request timed out. Try a smaller model or shorter context.") from exc
