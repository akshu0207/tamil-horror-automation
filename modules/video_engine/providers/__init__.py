"""Provider adapters for local and hosted animation services."""
from modules.video_engine.providers.base import AnimationJob, AnimationProvider, AnimationRequest
from modules.video_engine.providers.kling_manual import KlingManualProvider
from modules.video_engine.providers.registry import AnimationProviderRegistry

__all__ = ["AnimationJob", "AnimationProvider", "AnimationRequest", "AnimationProviderRegistry", "KlingManualProvider"]
