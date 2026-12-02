"""Language codes and the output-language instruction for the language model prompts."""

from __future__ import annotations

from typing import Optional, Tuple

DEFAULT_LANGUAGE = "de"

# names as the German prompts use them ("auf Englisch")
NAMES_DE = {"de": "Deutsch", "en": "Englisch", "fr": "Französisch", "it": "Italienisch", "es": "Spanisch",
            "nl": "Niederländisch", "pt": "Portugiesisch", "pl": "Polnisch"}
# the closing instruction, written in the target language itself: a German prompt that only says
# "auf Englisch" (or, before, "auf En") let models answer in German (#51 measurement)
WRITE_IN = {
    "de": "Schreibe deine Antwort auf Deutsch.",
    "en": "Write your answer in English, even though these instructions are in German.",
    "fr": "Rédige ta réponse en français, même si ces instructions sont en allemand.",
    "it": "Scrivi la tua risposta in italiano, anche se queste istruzioni sono in tedesco.",
    "es": "Escribe tu respuesta en español, aunque estas instrucciones estén en alemán.",
    "nl": "Schrijf je antwoord in het Nederlands, ook al zijn deze instructies in het Duits.",
    "pt": "Escreve a tua resposta em português, mesmo que estas instruções estejam em alemão.",
    "pl": "Napisz odpowiedź po polsku, mimo że te instrukcje są po niemiecku.",
}


def normalize_language(language: Optional[str]) -> str:
    """
    Reduce a configured language to the code WhisperX expects.

    PodcastEntry.language carries values such as "de", "deutsch" or "en-US";
    WhisperX wants a bare two-letter code.
    """
    if not language:
        return DEFAULT_LANGUAGE

    code = str(language).strip().lower().replace("_", "-")
    if not code:
        return DEFAULT_LANGUAGE

    aliases = {
        "deutsch": "de",
        "german": "de",
        "english": "en",
        "englisch": "en",
    }
    if code in aliases:
        return aliases[code]

    return code.split("-")[0]


def output_language(language: Optional[str]) -> Tuple[str, str]:
    """
    For a configured language ("de", "english", "en-US", ...): its German name for the
    prompt ("Englisch") and a closing instruction in that language itself.
    """
    code = normalize_language(language)
    name = NAMES_DE.get(code, code)
    return name, WRITE_IN.get(code, f"Schreibe deine Antwort auf {name} (Sprachcode {code}).")
