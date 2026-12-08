"""Quiz generation from the indexed study materials."""
import json
import logging
import random
import re

from llama_index.core import Settings

if __package__:
    from .rag import sample_chunks
else:
    from rag import sample_chunks

log = logging.getLogger("astu.study")

MAX_CONTEXT_CHARS = 24_000


def _json_list(prompt: str) -> list:
    """Ask the LLM for a JSON array; retry once if the reply can't be parsed."""
    for attempt in range(2):
        raw = Settings.llm.complete(prompt).text
        match = re.search(r"\[.*\]", raw, re.S)
        if match:
            try:
                data = json.loads(match.group(0))
                if isinstance(data, list):
                    return data
            except json.JSONDecodeError:
                pass
        log.warning("Unparseable JSON from model (attempt %d)", attempt + 1)
    raise RuntimeError("The model did not return a usable result. Please try again.")


def generate_quiz(topic: str, file_name: str | None, n: int, difficulty: str) -> list[dict]:
    chunks = sample_chunks(topic, file_name, limit=min(max(n * 2, 8), 20))
    context = "\n---\n".join(chunks)[:MAX_CONTEXT_CHARS]
    prompt = (
        f"Using ONLY the study material below, write {n} multiple-choice questions "
        f"at {difficulty} difficulty. Each question must be answerable from the material, "
        "have exactly one clearly correct option and three plausible wrong options.\n"
        "Return ONLY a JSON array, no commentary. Each item: "
        '{"question": str, "options": [4 strings without letter prefixes], '
        '"answer_index": 0-3, "explanation": "one or two sentences citing the material"}.\n\n'
        f"Study material:\n{context}"
    )
    quiz = []
    for item in _json_list(prompt):
        try:
            options = [str(o).strip() for o in item["options"]]
            idx = int(item["answer_index"])
            question = str(item["question"]).strip()
            if not question or len(options) < 2 or len(set(options)) != len(options):
                continue
            if not 0 <= idx < len(options):
                continue
            correct = options[idx]
            random.shuffle(options)  # models like to put the answer in the same slot
            quiz.append(
                {
                    "question": question,
                    "options": options,
                    "answer_index": options.index(correct),
                    "explanation": str(item.get("explanation", "")).strip(),
                }
            )
        except (KeyError, TypeError, ValueError, AttributeError):
            continue
    if not quiz:
        raise RuntimeError("Could not build a quiz from that material. Please try again.")
    return quiz[:n]