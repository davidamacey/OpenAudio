"""
AudioSet Utilities

Shared category mapping for AudioSet-based models (YAMNet, BEATs, AST).
All three models use AudioSet's 527-class ontology.
"""

import logging

logger = logging.getLogger(__name__)

# Category mapping keywords - maps label substrings to high-level categories
_CATEGORY_KEYWORDS: dict[str, str] = {
    # Human
    "speech": "Human",
    "singing": "Human",
    "shout": "Human",
    "scream": "Human",
    "laughter": "Human",
    "crying": "Human",
    "cough": "Human",
    "sneeze": "Human",
    "breathing": "Human",
    "snoring": "Human",
    "hiccup": "Human",
    "crowd": "Human",
    "applause": "Human",
    "chewing": "Human",
    "gargling": "Human",
    "burping": "Human",
    "whistling": "Human",
    "clapping": "Human",
    "footsteps": "Human",
    "finger snapping": "Human",
    "baby": "Human",
    "child": "Human",
    "male": "Human",
    "female": "Human",
    "conversation": "Human",
    # Music
    "music": "Music",
    "guitar": "Music",
    "piano": "Music",
    "drum": "Music",
    "violin": "Music",
    "flute": "Music",
    "trumpet": "Music",
    "harmonica": "Music",
    "organ": "Music",
    "synthesizer": "Music",
    "bass": "Music",
    "banjo": "Music",
    "sitar": "Music",
    "mandolin": "Music",
    "ukulele": "Music",
    "harp": "Music",
    "accordion": "Music",
    "bagpipe": "Music",
    "cymbal": "Music",
    "tambourine": "Music",
    "marimba": "Music",
    "xylophone": "Music",
    "orchestra": "Music",
    "choir": "Music",
    "beat": "Music",
    "melody": "Music",
    "rhythm": "Music",
    # Animal
    "dog": "Animal",
    "cat": "Animal",
    "bird": "Animal",
    "rooster": "Animal",
    "chicken": "Animal",
    "frog": "Animal",
    "insect": "Animal",
    "cricket": "Animal",
    "bee": "Animal",
    "cow": "Animal",
    "pig": "Animal",
    "horse": "Animal",
    "sheep": "Animal",
    "goat": "Animal",
    "snake": "Animal",
    "whale": "Animal",
    "animal": "Animal",
    "bark": "Animal",
    "meow": "Animal",
    "chirp": "Animal",
    "howl": "Animal",
    "purr": "Animal",
    # Vehicle
    "vehicle": "Vehicle",
    "car": "Vehicle",
    "truck": "Vehicle",
    "bus": "Vehicle",
    "motorcycle": "Vehicle",
    "train": "Vehicle",
    "aircraft": "Vehicle",
    "helicopter": "Vehicle",
    "engine": "Vehicle",
    "horn": "Vehicle",
    "bicycle": "Vehicle",
    "boat": "Vehicle",
    "subway": "Vehicle",
    "airplane": "Vehicle",
    "jet": "Vehicle",
    # Impact
    "explosion": "Impact",
    "gunshot": "Impact",
    "fireworks": "Impact",
    "glass": "Impact",
    "breaking": "Impact",
    "slam": "Impact",
    "bang": "Impact",
    "crash": "Impact",
    "thump": "Impact",
    "knock": "Impact",
    "hammer": "Impact",
    "crack": "Impact",
    # Nature
    "water": "Nature",
    "rain": "Nature",
    "wind": "Nature",
    "thunder": "Nature",
    "stream": "Nature",
    "ocean": "Nature",
    "waves": "Nature",
    "fire": "Nature",
    "earthquake": "Nature",
    "waterfall": "Nature",
    # Ambient / Environment
    "silence": "Ambient",
    "static": "Ambient",
    "noise": "Ambient",
    "hum": "Ambient",
    "buzz": "Ambient",
    "siren": "Ambient",
    "alarm": "Ambient",
    "bell": "Ambient",
    "telephone": "Ambient",
    "ringtone": "Ambient",
    "clock": "Ambient",
    "tick": "Ambient",
    "door": "Ambient",
    "microwave": "Ambient",
    "vacuum": "Ambient",
    "dishwasher": "Ambient",
    "keyboard": "Ambient",
    "mouse": "Ambient",
    "typing": "Ambient",
    "saw": "Ambient",
    "power tool": "Ambient",
}


def get_category(label: str) -> str:
    """Get high-level category for an AudioSet class label.

    Args:
        label: AudioSet class name (e.g., "Dog", "Speech", "Music")

    Returns:
        Category string (Human, Music, Animal, Vehicle, Impact, Nature, Ambient, Other)
    """
    label_lower = label.lower()
    for keyword, category in _CATEGORY_KEYWORDS.items():
        if keyword in label_lower:
            return category
    return "Other"
