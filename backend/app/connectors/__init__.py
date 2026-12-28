import httpx

from .base import BaseSocialConnector, ConnectorError, SocialSettings
from .instagram import InstagramConnector
from .optional import FacebookConnector, LinkedInConnector, TikTokConnector
from .youtube import YouTubeConnector

__all__ = [
    "BaseSocialConnector",
    "ConnectorError",
    "SocialSettings",
    "InstagramConnector",
    "YouTubeConnector",
    "TikTokConnector",
    "FacebookConnector",
    "LinkedInConnector",
    "PROVIDERS",
    "social_client",
]

PROVIDERS = {
    cls.platform: cls
    for cls in (
        InstagramConnector,
        YouTubeConnector,
        TikTokConnector,
        FacebookConnector,
        LinkedInConnector,
    )
}


def social_client():
    return httpx.AsyncClient(timeout=10, follow_redirects=False)
