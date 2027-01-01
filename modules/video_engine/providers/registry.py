"""Small explicit registry for selecting animation providers."""
from modules.video_engine.providers.base import AnimationProvider
from modules.video_engine.providers.google_flow_cli import GoogleFlowCLIProvider
from modules.video_engine.providers.kling_manual import KlingManualProvider


class AnimationProviderRegistry:
    """Register providers explicitly; no paid provider is selected implicitly."""

    def __init__(self) -> None:
        self._providers: dict[str, AnimationProvider] = {}

    def register(self, provider: AnimationProvider) -> None:
        key = provider.provider_id.strip().lower()
        if not key:
            raise ValueError("Provider ID cannot be empty.")
        if key in self._providers:
            raise ValueError(f"Animation provider already registered: {key}")
        self._providers[key] = provider

    def get(self, provider_id: str) -> AnimationProvider:
        key = provider_id.strip().lower()
        try:
            return self._providers[key]
        except KeyError as exc:
            raise KeyError(f"Animation provider is not registered: {key}") from exc

    @classmethod
    def with_free_first_defaults(cls) -> "AnimationProviderRegistry":
        registry = cls()
        registry.register(GoogleFlowCLIProvider())
        registry.register(KlingManualProvider())
        return registry
