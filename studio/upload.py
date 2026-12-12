"""Optional: upload with the YouTube Data API (upload.mode: api).

IMPORTANT: Google locks videos uploaded through an UNVERIFIED API project to PRIVATE until the
project passes an audit. That's why the default is the manual package. See docs/UPLOAD_SETUP.md.
Quota: each upload costs ~100 units of the default 10,000/day; thumbnails.set needs a verified channel.
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SECRETS = ROOT / "secrets"
SCOPES = ["https://www.googleapis.com/auth/youtube.upload", "https://www.googleapis.com/auth/youtube"]


def authorize(cfg: dict):
    """One time: opens a Google login on http://localhost:8080 and saves secrets/token.json."""
    from google_auth_oauthlib.flow import InstalledAppFlow
    flow = InstalledAppFlow.from_client_secrets_file(str(SECRETS / "client_secret.json"), SCOPES)
    creds = flow.run_local_server(host="localhost", bind_addr="0.0.0.0", port=8080, open_browser=False)
    (SECRETS / "token.json").write_text(creds.to_json())
    print("Saved secrets/token.json (never commit it).")


def _service():
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    creds = Credentials.from_authorized_user_file(str(SECRETS / "token.json"), SCOPES)
    if not creds.valid and creds.refresh_token:
        creds.refresh(Request())
        (SECRETS / "token.json").write_text(creds.to_json())
    return build("youtube", "v3", credentials=creds)


def _insert(yt, path: str, title: str, description: str, tags: list, up: dict) -> str:
    from googleapiclient.http import MediaFileUpload
    status = {"privacyStatus": up.get("privacy", "private"),
              "selfDeclaredMadeForKids": False,
              "containsSyntheticMedia": True}          # synthetic voice: disclose it
    if up.get("publish_at"):
        status.update(privacyStatus="private", publishAt=up["publish_at"])
    body = {"snippet": {"title": title[:100], "description": description[:5000], "tags": tags[:15],
                        "categoryId": str(up.get("category_id", "28")), "defaultLanguage": "en"},
            "status": status}
    req = yt.videos().insert(part="snippet,status", body=body,
                             media_body=MediaFileUpload(path, chunksize=8 * 1024 * 1024, resumable=True))
    resp = None
    while resp is None:
        _, resp = req.next_chunk()
    return resp["id"]


def upload_all(cfg: dict, state: dict) -> dict:
    up, meta = cfg.get("upload", {}), state["metadata"]
    yt = _service()
    vid = _insert(yt, state["video_path"], meta["title"], meta["description"], meta.get("tags", []), up)
    result = {"status": "uploaded", "video_id": vid, "url": f"https://youtu.be/{vid}", "shorts": []}
    try:
        from googleapiclient.http import MediaFileUpload
        yt.thumbnails().set(videoId=vid, media_body=MediaFileUpload(state["thumbnail_path"])).execute()
    except Exception as e:                                   # needs a phone-verified channel
        result["thumbnail_error"] = str(e)[:200]
    try:
        from googleapiclient.http import MediaFileUpload
        yt.captions().insert(part="snippet", body={"snippet": {"videoId": vid, "language": "en", "name": "English"}},
                             media_body=MediaFileUpload(state["captions_path"])).execute()
    except Exception as e:
        result["captions_error"] = str(e)[:200]
    if up.get("upload_shorts", True):
        for n, short in enumerate(state.get("shorts", []), 1):
            desc = f"Full video: https://youtu.be/{vid}\n\n#shorts"
            result["shorts"].append(_insert(yt, short, f"{meta.get('thumbnail_text', meta['title'])} #shorts"[:100],
                                            desc, meta.get("tags", []), up))
    (Path(state["out_dir"]) / "upload_result.json").write_text(json.dumps(result, indent=2))
    return result
