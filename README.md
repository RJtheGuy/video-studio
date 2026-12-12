# Video Studio

Turns **your own code** into a finished YouTube video, Shorts and a thumbnail, with no recording,
no editing and no camera. A LangGraph pipeline on your PC, using your local Ollama (qwen3:8b).

Your part, about 20 minutes per video:
1. **Pick** one of 5 ideas.
2. **Edit the script** (`output/<run>/script.yaml`): add your opinion and real results. This is what makes
   the channel yours (and keeps it clear of YouTube's "inauthentic/mass-produced" rules).
3. **Watch and approve.** Then upload with `UPLOAD_ME.md` (about 2 minutes in YouTube Studio).

```
scout -> pick(YOU) -> write_script -> review_script(YOU) -> render_scene x N (parallel)
      -> assemble -> package -> review_video(YOU) -> publish -> report
```

| Step | What happens |
|---|---|
| scout | reads `sources/` (your projects) + optional YouTube trends -> 5 ideas |
| write_script | scenes: title, bullets, code, diagram, **terminal (your code really runs, filmed)**, outro. Rules in `STYLE.md` |
| render_scene | voice (Kokoro, on the CPU) + pictures (Pillow/Graphviz) + clip (ffmpeg), all scenes in parallel |
| assemble | full 1920x1080 video, burned captions, chapters |
| package | Shorts 1080x1920 (scenes marked `short: true`), thumbnail, title/description/tags |
| publish | **manual package by default**; API upload optional (see docs/UPLOAD_SETUP.md) |

## Start (Docker only, nothing else on your PC)

```bash
docker compose build                                  # studio image
docker compose --profile build-only build demo        # sandbox for terminal scenes
docker compose --profile setup run --rm voices        # one time: Kokoro voice (~120 MB) + samples in output/voice_samples
cp -r ../my-project sources/my-project                # COPIES of your code (personal projects only)
docker compose run --rm studio                        # make a video
```
Try it without a model: `docker compose run --rm -e STUDIO_LLM=scripted studio --idea 1`.
Results: `output/<date-time>/` -> `video.mp4`, `short_1.mp4`, `thumbnail.png`, `captions.srt`,
`UPLOAD_ME.md`, `STUDIO_REPORT.md` (the trace of every step).

## Change things
- Channel name, colours, topics, voice: `config.yaml`
- How scripts sound: `STYLE.md`
- Voice: `voice.kokoro_voice` (hear them in output/voice_samples); faster/lighter: `voice.engine: piper`

## Safety
- Terminal scenes run in a throwaway container: no network, not root, 1 GB, 60 s, deleted after.
- Your Ollama is used as it is (qwen3:8b, num_ctx 8192): no model or setting changes.
- `secrets/`, `.env`, `output/`, `voices/` are git-ignored.
- **Only your personal projects in `sources/`. Never your employer's code, clients or projects.**
- Tick "Altered or synthetic content" when uploading (the voice is synthetic).

## Tests
`pip install -r requirements.txt && STUDIO_LLM=scripted STUDIO_VOICE=silent STUDIO_SANDBOX=local pytest -q`
(9 tests: script format, captions, real demo run, full pipeline with a human edit, stop at review.)
