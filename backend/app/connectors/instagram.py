from backend.app.models import Platform

from .base import BaseSocialConnector, ConnectorError, Insights, Media, Profile

GRAPH = "https://graph.instagram.com"
SWITCH = (
    "Instagram requires a Professional account. In Instagram settings, open Account type "
    "and tools, switch to a professional account, then choose Creator or Business."
)


class InstagramConnector(BaseSocialConnector):
    platform = Platform.INSTAGRAM
    auth_url = "https://www.instagram.com/oauth/authorize"
    token_url = "https://api.instagram.com/oauth/access_token"
    scopes = ("instagram_business_basic", "instagram_business_manage_insights")
    capabilities = (
        "professional_profile",
        "recent_media",
        "read_insights",
        "audience_demographics",
    )
    separator = ","

    def auth_params(self, verifier):
        return {"enable_fb_login": "0"}

    async def exchange_code(self, code, verifier):
        self.require_ready()
        form = {
            **self.credentials(),
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": self.redirect,
        }
        payload = await self.request(
            "POST", self.token_url, files={k: (None, v) for k, v in form.items()}
        )
        if "data" in payload:
            if not isinstance(payload["data"], list) or len(payload["data"]) != 1:
                raise ConnectorError()
            payload = payload["data"][0]
        short = self.tokens(payload)
        return self.tokens(
            await self.request(
                "GET",
                GRAPH + "/access_token",
                params={
                    "grant_type": "ig_exchange_token",
                    "client_secret": self.secret,
                    "access_token": short.access,
                },
            )
        )

    async def refresh_token(self, tokens):
        return self.tokens(
            await self.request(
                "GET",
                GRAPH + "/refresh_access_token",
                params={"grant_type": "ig_refresh_token", "access_token": tokens.access},
            )
        )

    async def fetch_profile(self, token):
        row = await self.request(
            "GET",
            f"{GRAPH}/{self.version}/me",
            token,
            params={"fields": "id,user_id,username,account_type,followers_count"},
        )
        if row.get("account_type") not in {"BUSINESS", "MEDIA_CREATOR", "CREATOR"}:
            raise ConnectorError("PROFESSIONAL_REQUIRED", SWITCH)
        return Profile(id=row["id"], name=row["username"], followers=row.get("followers_count"))

    async def fetch_recent_media_insights(self, token, profile):
        base = f"{GRAPH}/{self.version}"
        result = Insights()
        media = await self.request(
            "GET",
            f"{base}/{profile.id}/media",
            token,
            params={
                "fields": "id,caption,timestamp,media_type,like_count,comments_count",
                "limit": 20,
            },
        )
        for item in media["data"]:
            metrics = {}
            try:
                report = await self.request(
                    "GET", f"{base}/{item['id']}/insights", token, params={"metric": "views,shares"}
                )
                for metric in report["data"]:
                    if metric.get("values"):
                        metrics[metric["name"]] = metric["values"][0].get("value")
            except ConnectorError as exc:
                if exc.status not in ("RESTRICTED", "INSIGHTS_UNAVAILABLE"):
                    raise
                result.restriction = "MEDIA_" + exc.status
            result.media.append(
                Media(
                    id=item["id"],
                    published_at=item["timestamp"],
                    caption=item.get("caption"),
                    media_format=item["media_type"],
                    likes=item.get("like_count"),
                    comments=item.get("comments_count"),
                    views=metrics.get("views"),
                    shares=metrics.get("shares"),
                )
            )
        try:
            report = await self.request(
                "GET",
                f"{base}/{profile.id}/insights",
                token,
                params={
                    "metric": "follower_demographics",
                    "period": "lifetime",
                    "metric_type": "total_value",
                    "breakdown": "age",
                    "timeframe": "last_30_days",
                },
            )
            result.audience = [
                {"age_group": row["dimension_values"][0], "followers": row["value"]}
                for metric in report["data"]
                if metric["name"] == "follower_demographics"
                for group in metric.get("total_value", {}).get("breakdowns", [])
                for row in group["results"]
            ] or None
        except ConnectorError as exc:
            if exc.status not in ("RESTRICTED", "INSIGHTS_UNAVAILABLE"):
                raise
            result.restriction = "AUDIENCE_" + exc.status
        return result

    async def revoke(self, tokens):
        payload = await self.request(
            "DELETE", f"{GRAPH}/{self.version}/me/permissions", tokens.access
        )
        return payload.get("success") is True
