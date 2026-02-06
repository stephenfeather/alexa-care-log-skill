"""Symptom keyword extraction from free-text utterances."""

import re
from typing import Set

# Predefined symptom keywords from spec
SYMPTOM_KEYWORDS: Set[str] = {
    # Pain-related
    "pain",
    "ache",
    "aching",
    "sore",
    "soreness",
    "hurt",
    "hurting",
    "cramp",
    "cramping",
    "cramps",
    "stiff",
    "stiffness",
    # GI
    "nausea",
    "nauseous",
    "vomiting",
    "vomit",
    "diarrhea",
    "constipation",
    "constipated",
    "bloating",
    "bloated",
    # Respiratory
    "cough",
    "coughing",
    "wheeze",
    "wheezing",
    "congestion",
    "congested",
    "short of breath",
    "shortness of breath",
    "breathing",
    # Neurological
    "dizzy",
    "dizziness",
    "headache",
    "confused",
    "confusion",
    "foggy",
    "disoriented",
    # General
    "tired",
    "fatigue",
    "fatigued",
    "weak",
    "weakness",
    "fever",
    "feverish",
    "chills",
    "swelling",
    "swollen",
    # Behavioral/Mental
    "anxious",
    "anxiety",
    "agitated",
    "agitation",
    "restless",
    "restlessness",
    "irritable",
    "upset",
    # Sleep
    "insomnia",
    "sleepless",
    "drowsy",
    "drowsiness",
    # Other common symptoms
    "itching",
    "itchy",
    "rash",
    "numbness",
    "tingling",
    "burning",
    "tremor",
    "shaking",
    "falling",
    "fell",
}

# Multi-word phrases to check (before word tokenization)
MULTI_WORD_KEYWORDS: Set[str] = {
    "short of breath",
    "shortness of breath",
    "acting strange",
    "rough night",
    "bad night",
    "poor sleep",
    "loss of appetite",
    "no appetite",
}


def extract_keywords(text: str) -> list[str]:
    """
    Extract symptom keywords from free-text utterance.

    Args:
        text: The raw utterance text

    Returns:
        List of matched keywords (deduplicated, lowercase)

    Note:
        Keywords are extracted from speech-to-text output, so misheard
        words may produce spurious tags. The original utterance is always
        preserved for context.
    """
    if not text:
        return []

    text_lower = text.lower()
    found_keywords: Set[str] = set()

    # First check multi-word phrases
    for phrase in MULTI_WORD_KEYWORDS:
        if phrase in text_lower:
            found_keywords.add(phrase)

    # Then check single-word keywords
    # Tokenize by splitting on non-alphanumeric characters
    words = re.findall(r"\b[a-z]+\b", text_lower)

    for word in words:
        if word in SYMPTOM_KEYWORDS:
            found_keywords.add(word)

    return sorted(found_keywords)
