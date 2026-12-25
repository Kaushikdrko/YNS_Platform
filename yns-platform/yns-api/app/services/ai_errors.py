"""Failures of an AI call that callers can see.

Messages are fixed text, and none of these subclass ValueError: several routers
turn a ValueError into a 400 that quotes it.
"""


class AIError(Exception):
    pass


class AITimeoutError(AIError):
    def __init__(self) -> None:
        super().__init__("The AI request took too long.")


class AIOutputError(AIError):
    """The output never matched the requested schema."""

    def __init__(self) -> None:
        super().__init__("The AI response did not match the expected format.")


class AIUnavailableError(AIError):
    """The provider could not be reached."""

    def __init__(self) -> None:
        super().__init__("The AI service could not be reached.")


class AIBusyError(AIUnavailableError):
    """This process already has as many Gemini calls in flight as it may.

    A kind of "unavailable", so whoever retries those later retries this too.
    """

    def __init__(self) -> None:
        AIError.__init__(self, "The AI service is busy.")
