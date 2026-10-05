class AgentFailure(Exception):
    """Fails with a code from the error contract; the API and the event log show it as is."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
