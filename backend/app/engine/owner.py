"""What a person does about the engine that this app cannot: an engine shared with OpenTranscribe
(`Settings.engine_shared`) is started there, and its models are installed there."""

from __future__ import annotations

from typing import Final

from app.core.config import get_settings

LIBRARY: Final = "OpenTranscribe's model library"
# By the engine's code of a capability (`capability.SlotOff`), of a failed call (`ErrorReason`), or, for a call
# without one, by its gRPC status.
_THERE: Final[dict[str, str]] = {
    "not_installed": f"install it in {LIBRARY}",
    "MODEL_NOT_INSTALLED": f"install it in {LIBRARY}",
    "licence": f"accept it in {LIBRARY}",
    "LICENCE_NOT_ACCEPTED": f"accept it in {LIBRARY}",
    "UNAUTHENTICATED": "run ./setup-openaudio.sh to copy OpenTranscribe's again, then ./openaudio.sh restart",
    "UNAVAILABLE": "it is OpenTranscribe's, which must run with --with-engine-share openaudio",
}


def with_advice(sentence: str, code: str) -> str:
    """`sentence`, with what to do in OpenTranscribe when the engine is shared and that helps."""
    advice = _THERE.get(code) if get_settings().engine_shared else None
    return f"{sentence}; {advice}" if advice else sentence
