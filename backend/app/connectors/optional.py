from backend.app.models import Platform

from .base import BaseSocialConnector, Insights, Media, Profile


class TikTokConnector(BaseSocialConnector):
    platform = Platform.TIKTOK
    auth_url = "https://www.tiktok.com/v2/auth/authorize/"
    token_url = "https://open.tiktokapis.com/v2/oauth/token/"
    client_key = "client_key"
    scopes = ("user.info.basic", "video.list")
    capabilities = ("profile", "public_video_metadata")
    separator = ","

    async def fetch_profile(self, token):
        data = await self.request(
            "GET",
            "https://open.tiktokapis.com/v2/user/info/",
            token,
            params={"fields": "open_id,display_name"},
        )
        row = data["data"]["user"]
        return Profile(id=row["open_id"], name=row["display_name"])

    async def fetch_recent_media_insights(self, token, profile):
        data = await self.request(
            "POST",
            "https://open.tiktokapis.com/v2/video/list/",
            token,
            params={"fields": "id,create_time,video_description"},
            json={"max_count": 20},
        )
        return Insights(
            media=[
                Media(
                    id=row["id"],
                    published_at=row["create_time"],
                    caption=row.get("video_description"),
                    media_format="VIDEO",
                )
                for row in data["data"]["videos"]
            ]
        )

    async def revoke(self, tokens):
        await self.request(
            "POST",
            "https://open.tiktokapis.com/v2/oauth/revoke/",
            data={**self.credentials(), "token": tokens.access},
        )
        return True


class LinkedInConnector(BaseSocialConnector):
    platform = Platform.LINKEDIN
    auth_url = "https://www.linkedin.com/oauth/v2/authorization"
    token_url = "https://www.linkedin.com/oauth/v2/accessToken"
    scopes = ("openid", "profile")

    async def fetch_profile(self, token):
        data = await self.request("GET", "https://api.linkedin.com/v2/userinfo", token)
        return Profile(id=data["sub"], name=data["name"])


class FacebookConnector(BaseSocialConnector):
    platform = Platform.FACEBOOK
    scopes = ("public_profile",)

    @property
    def auth_url(self):
        return f"https://www.facebook.com/{self.version}/dialog/oauth"

    @property
    def token_url(self):
        return f"https://graph.facebook.com/{self.version}/oauth/access_token"

    async def fetch_profile(self, token):
        row = await self.request(
            "GET",
            f"https://graph.facebook.com/{self.version}/me",
            token,
            params={"fields": "id,name"},
        )
        return Profile(id=row["id"], name=row["name"])

    async def revoke(self, tokens):
        result = await self.request(
            "DELETE", f"https://graph.facebook.com/{self.version}/me/permissions", tokens.access
        )
        return result.get("success") is True
