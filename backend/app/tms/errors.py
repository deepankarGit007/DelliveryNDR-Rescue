class TMSError(Exception):
    """Base class for TMS failures."""


class TMSRejected(TMSError):
    """The TMS refused the request (4xx). Retrying the same request will not help."""

    def __init__(self, status: int, body: object):
        # The body can echo customer data, so it stays out of the message.
        super().__init__(f"TMS rejected the request with HTTP {status}")
        self.status = status
        self.body = body
        error = body.get("error") if isinstance(body, dict) else None
        # For example BAD_DATE, NOT_SERVICEABLE or NOT_FOUND.
        self.code: str = error.get("code", "") if isinstance(error, dict) else ""


class TMSMismatch(TMSError):
    """The TMS answered 200 but its state is not what we asked for.

    It does this when an idempotency key is reused with different data: it
    replays the first result and ignores the new request. The customer must not
    be told that the change went through.
    """


class TMSUnavailable(TMSError):
    """Every retry failed.

    After a write the outcome is unknown: the TMS may have applied it. Try again
    later with the same idempotency key, never with a new one.
    """
