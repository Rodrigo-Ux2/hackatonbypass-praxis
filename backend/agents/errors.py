class AgentFailure(Exception):
    """Fails with a code from the error contract; the API and the event log show it as is."""

    def __init__(self, code: str, message: str, retryable: bool = False) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        # Transient provider failures (connection, timeout, 408/409/429/5xx); the graph retries them within budget.
        self.retryable = retryable
