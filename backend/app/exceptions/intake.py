class IntakeSourceError(Exception):
    def __init__(self, code: str, message: str, *, http_status: int | None = None, field: str | None = None) -> None:
        super().__init__(f"{code}: {message}")
        self.code = code
        self.http_status = http_status
        self.field = field
        self.refusal = False
