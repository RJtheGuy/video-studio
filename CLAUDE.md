# video-studio: notes for Claude Code
- Pipeline: studio/graph.py (LangGraph), steps in studio/nodes.py, pictures studio/visuals.py, ffmpeg studio/media.py.
- Three human interrupts: pick, review_script, review_video. Never remove them (YouTube authenticity + quality).
- Tests: `STUDIO_LLM=scripted STUDIO_VOICE=silent STUDIO_SANDBOX=local pytest -q` (all must pass).
- Do not change Ollama models or settings (Taaluma has GPU priority). qwen3:8b, num_ctx 8192.
- Generated/demo code runs only in the Docker sandbox (studio/sandbox.py); `local` mode is for tests only.
- libass subtitle sizes/margins are in 288-unit script space, not pixels.
- Never commit .env or secrets/. Only personal projects in sources/ (nothing from the employer).
- Upload default is manual: API uploads from unverified projects are locked private.
