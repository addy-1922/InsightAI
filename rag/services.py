import os

from anthropic import Anthropic, APIError


def generate_answer(question, context_chunks, model=None, history=None):
    api_key = os.getenv("ANTHROPIC_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError(
            "ANTHROPIC_API_KEY is missing. Add it to your environment variables."
        )

    context = "\n\n".join(
        f"[Source {i + 1} | Chunk {item['chunk_index']} | Page {item.get('page_number') or 'N/A'}]\n{item['content']}"
        for i, item in enumerate(context_chunks)
    )

    messages = []
    for item in (history or [])[-8:]:
        role = "user" if item.role == "user" else "assistant"
        content = (item.content or "").strip()
        if content:
            messages.append({"role": role, "content": content[:4000]})

    messages.append({
        "role": "user",
        "content": (
            f"DOCUMENT CONTEXT:\n{context}\n\n"
            f"USER QUESTION:\n{question}"
        ),
    })

    system_prompt = (
        "You are InsightAI, a careful research assistant. "
        "Answer the user's question using ONLY the supplied document context. "
        "If the context does not contain the answer, clearly say that the document "
        "does not provide enough information. Do not invent facts. "
        "Cite supporting material inline as [Source 1], [Source 2], matching "
        "the source labels in the document context. Be clear and concise."
    )

    selected_model = model or os.getenv(
        "ANTHROPIC_MODEL", "claude-sonnet-4-5-20250929"
    )

    try:
        client = Anthropic(api_key=api_key, timeout=90.0, max_retries=2)
        response = client.messages.create(
            model=selected_model,
            max_tokens=1200,
            temperature=0.2,
            system=system_prompt,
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
