# Uploading

## Default: manual (recommended for the first months)
Each run writes `output/<run>/UPLOAD_ME.md`: title, description (with chapters), tags, which files to use.
In YouTube Studio: Create → Upload → `video.mp4` → paste → thumbnail → "No, not made for kids"
→ Subtitles: upload `captions.srt` → **Altered or synthetic content: Yes** (the voice is synthetic)
→ Private or Schedule. About 2 minutes. Shorts: upload `short_N.mp4` the same way.

## Optional: automatic upload (upload.mode: api)
Google locks videos uploaded by an **unverified API project to private**. Until your project passes
the YouTube API audit, automatic upload only gives you private videos you must publish by hand anyway.

1. console.cloud.google.com → new project "video-studio" → enable **YouTube Data API v3**.
2. OAuth consent screen: External, add yourself as a test user. Scope: youtube.upload.
3. Credentials → OAuth client ID → **Desktop app** → download JSON → save as `secrets/client_secret.json`.
4. `docker compose run --rm --service-ports studio --auth` → open the printed URL, log in, allow.
   It saves `secrets/token.json` (never commit secrets/).
5. Ask for the audit: the "YouTube API Services - Audit and Quota Extension Form". Say it is a
   personal tool uploading your own videos to your own channel.
6. After approval: `upload: {mode: api, privacy: private, publish_at: "2027-..."}` in config.yaml.

Optional, read-only: an **API key** (Credentials → API key, restrict to YouTube Data API v3) in `.env` as
`YOUTUBE_API_KEY` lets the scout see popular recent titles in your topics. Each scout costs ~400 of
10,000 daily quota units.
