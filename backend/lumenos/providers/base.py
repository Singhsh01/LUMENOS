"""The contract every provider adapter implements. See docs/providers.md to add one."""

from dataclasses import asdict, dataclass, field


class ProviderError(Exception):
    """A provider failure in one normalised shape.

    retryable means the request certainly did no billable work, so sending it again cannot charge twice.
    """

    def __init__(self, code: str, message: str, *, retryable: bool = False):
        super().__init__(message)
        self.code, self.message, self.retryable = code, message, retryable


@dataclass(frozen=True)
class Model:
    id: str
    provider: str
    name: str
    summary: str
    aspect_ratios: tuple[str, ...]
    params: dict  # name -> {"type", "options"/"min"/"max", "default"}; anything absent is unsupported
    max_references: int = 0
    max_outputs: int = 1
    # USD per output image, keyed by the value of price_param. None means the price could not be verified.
    prices: dict | None = None
    price_param: str | None = None
    price_source: str = ""
    price_checked: str = ""
    limits: tuple[str, ...] = ()
    is_fixture: bool = False

    def dict(self):
        return asdict(self)

    def unit_price(self, params: dict) -> float | None:
        if self.prices is None:
            return None
        key = params.get(self.price_param) if self.price_param else "any"
        return self.prices.get(key)


@dataclass
class Reference:
    mime: str
    data: bytes


@dataclass
class ProviderRequest:
    model: Model
    prompt: str
    params: dict
    references: list[Reference] = field(default_factory=list)


@dataclass
class Result:
    """images is None while an asynchronous task is still running."""

    images: list[bytes] | None = None
    task: str | None = None
    meta: dict = field(default_factory=dict)


class ProviderAdapter:
    id: str
    name: str
    key_url: str = ""
    needs_key: bool = True
    # True when submit() returns a task that poll() can pick up again after a restart.
    resumable: bool = False

    def models(self) -> list[Model]:
        raise NotImplementedError

    def validate_key(self, key: str) -> None:
        """Raise ProviderError when the key is rejected. Must not trigger billable work."""
        raise NotImplementedError

    def submit(self, key: str, request: ProviderRequest) -> Result:
        raise NotImplementedError

    def poll(self, key: str, task: str) -> Result:
        raise NotImplementedError
