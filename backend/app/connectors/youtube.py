import base64
import hashlib
from datetime import UTC, datetime, timedelta

from backend.app.models import Platform

from .base import BaseSocialConnector, ConnectorError, Insights, Media, Profile

DATA = "https://www.googleapis.com/youtube/v3/"
REPORTS = "https://youtubeanalytics.googleapis.com/v2/reports"


class YouTubeConnector(BaseSocialConnector):
    platform = Platform.YOUTUBE
    auth_url = "https://accounts.google.com/o/oauth2/v2/auth"
    token_url = "https://oauth2.googleapis.com/token"
    scopes = (
        "https://www.googleapis.com/auth/youtube.readonly",
        "https://www.googleapis.com/auth/yt-analytics.readonly",
    )
    capabilities = ("profile", "public_videos", "read_insights", "audience_demographics")

    def auth_params(self, verifier):
        digest = hashlib.sha256(verifier.encode()).digest()
        return {
            "access_type": "offline",
            "prompt": "consent",
            "code_challenge_method": "S256",
            "code_challenge": base64.urlsafe_b64encode(digest).decode().rstrip("="),
        }

    async def fetch_profile(self, token):
        data = await self.request(
            "GET",
            DATA + "channels",
            token,
            params={"mine": "true", "part": "snippet,contentDetails,statistics"},
        )
        if not data["items"]:
            raise ConnectorError(
                "RESTRICTED", "Select a Google account that owns a YouTube channel"
            )
        if len(data["items"]) != 1:
            raise ConnectorError("RESTRICTED", "Authorize a single YouTube channel")
        row = data["items"][0]
        stats = row["statistics"]
        return Profile(
            id=row["id"],
            name=row["snippet"]["title"],
            followers=None if stats.get("hiddenSubscriberCount") else stats.get("subscriberCount"),
            uploads=row["contentDetails"]["relatedPlaylists"]["uploads"],
        )

    async def fetch_recent_media_insights(self, token, profile):
        result = Insights()
        uploads = await self.request(
            "GET",
            DATA + "playlistItems",
            token,
            params={"playlistId": profile.uploads, "part": "contentDetails", "maxResults": 50},
        )
        ids = [r["contentDetails"]["videoId"] for r in uploads["items"]]
        if ids:
            videos = await self.request(
                "GET",
                DATA + "videos",
                token,
                params={"part": "snippet,statistics,status", "id": ",".join(ids)},
            )
            for row in videos["items"]:
                snippet = row["snippet"]
                if row["status"]["privacyStatus"] != "public" or snippet["channelId"] != profile.id:
                    continue
                stats = row["statistics"]
                result.media.append(
                    Media(
                        id=row["id"],
                        published_at=snippet["publishedAt"],
                        caption=snippet["title"] + " " + snippet.get("description", ""),
                        media_format="VIDEO",
                        views=stats.get("viewCount"),
                        likes=stats.get("likeCount"),
                        comments=stats.get("commentCount"),
                    )
                )
        end = datetime.now(UTC).date() - timedelta(days=1)
        start = end - timedelta(days=27)
        try:
            report = await self.request(
                "GET",
                REPORTS,
                token,
                params={
                    "ids": "channel==MINE",
                    "startDate": start.isoformat(),
                    "endDate": end.isoformat(),
                    "metrics": "viewerPercentage",
                    "dimensions": "ageGroup,gender",
                },
            )
            result.audience = [
                {
                    "age_group": age,
                    "gender": gender,
                    "viewer_percentage": pct,
                    "start_date": start.isoformat(),
                    "end_date": end.isoformat(),
                }
                for age, gender, pct in report.get("rows", [])
            ] or None
        except ConnectorError as exc:
            if exc.status != "RESTRICTED":
                raise
            result.restriction = "AUDIENCE_RESTRICTED"
        return result

    async def revoke(self, tokens):
        await self.request(
            "POST",
            "https://oauth2.googleapis.com/revoke",
            data={"token": tokens.refresh or tokens.access},
        )
        return True
