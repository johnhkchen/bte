# moron — Motion Graphics Engine Reference

Last updated: 2026-02-12

Source: `../moron` (sibling repo, actively developed)

## What It Is

moron (Motion graphics, Obviously in Rust, Offline Natively) is a Rust-based
motion graphics engine that produces professional explainer videos from Rust
scene files. Optimized for LLM authorship — you describe a video in Rust code,
run `moron build`, and get a finished MP4.

## Invocation

CLI-only. No HTTP API, no Python library. BTE interacts with moron via
subprocess or, currently, by producing handoff artifacts (video briefs) for the
designer to work from.

```bash
moron build [path] --output output.mp4 --scene <name>   # Render to video
moron research <data_file> --topic "..."                 # Analyze data → briefs
moron setup [--chatterbox]                               # Download TTS models
```

### Key build flags

| Flag | Default | Purpose |
|------|---------|---------|
| `--output` | `output.mp4` | Output file path |
| `--scene` | `what-is-moron` | Scene name to render |
| `--width` / `--height` | 1920 / 1080 | Resolution |
| `--tts-backend` | `chatterbox` | TTS engine (chatterbox, kokoro, elevenlabs) |
| `--voice` | `narrator` | Voice preset or path |
| `--no-tts` | false | Skip TTS synthesis |
| `--keep-frames` | false | Retain intermediate PNGs |

## Scene Authoring

Scenes are Rust code implementing the `Scene` trait. A mutable facade `M`
controls all content and pacing:

```rust
impl Scene for MyScene {
    fn build(m: &mut M) {
        m.theme(Theme::default());
        m.voice(Voice::kokoro());

        m.title("My Video");
        m.narrate("This is the narration...");
        m.play(FadeIn);

        m.beat();
        m.clear();

        m.section("Key Point");
        m.steps(&["Item 1", "Item 2", "Item 3"]);
        m.play(Stagger(FadeUp.with_ease(Ease::OutBack)));
    }
}
```

### M facade methods

- **Content**: `narrate(text)`, `show(text)`, `title()`, `section()`,
  `metric()`, `steps()`, `data(component, payload)`
- **Pacing**: `beat()`, `breath()`, `wait(duration)`, `hold()`, `hold_for()`,
  `hold_extra()`
- **Animation**: `play(technique)` — composable animation techniques
  (FadeIn, FadeUp, Stagger, etc.)
- **Configuration**: `theme(Theme)`, `voice(Voice)`
- **Flow**: `clear()` — blank screen between slides

## Rendering Pipeline

1. Rust `M` facade builds a timeline (segments of narration, animations, silence)
2. TTS synthesis converts narration text → audio clips + durations
3. Durations resolve timeline frame count
4. Chromium CDP captures React component frames as PNGs
5. FFmpeg encodes PNGs → H.264 video
6. FFmpeg muxes audio track → final MP4

## Output

- **Video**: MP4 (H.264 or H.265), AAC 128kbps stereo audio
- **Default resolution**: 1920x1080 @ 30fps (configurable up to 3840x2160 @ 60fps)

## TTS Backends

| Backend | Type | Notes |
|---------|------|-------|
| Kokoro | Offline | ~330MB model download, decent quality |
| Chatterbox | Offline | Voice cloning capable, separate binary |
| ElevenLabs | Cloud | Requires API key, highest quality |

## Architecture

Cargo workspace with 8 crates:

- **moron-core**: Scene graph, timeline, frame sequencing, Chromium bridge, FFmpeg
- **moron-voice**: TTS abstraction with pluggable backends
- **moron-narrator**: BAML-powered narrative intelligence (data → research briefs)
- **moron-scenes**: Built-in example scenes
- **moron-techniques**: 30+ composable animation techniques
- **moron-themes**: Visual theme definitions
- **moron-macros**: Proc macros (placeholder, not yet used)
- **moron-cli**: CLI entry point

React component library at `packages/ui/` handles visual rendering (must be
pre-built to `packages/ui/dist/index.html`).

## Maturity

Functional and producing real videos. Multiple MP4 outputs in the repo
demonstrate end-to-end pipeline working. Specification v1.1 locked as of
2026-02-09. ~22.6K lines of Rust.

## BTE Integration Model (current)

BTE does **not** invoke moron directly. The MVE Generator (S-003) produces a
structured `video-brief.md` as a handoff artifact. The designer reads the brief
and builds the moron scene independently. Once the video is produced, the
designer provides a video embed URL which gets set on the landing page's
`video_embed_url` field.

Future automation (generating Rust scene files via LLM and running `moron build`
as a subprocess) is possible but not currently in scope.

## Prerequisites for Direct Invocation (future)

If BTE ever invokes moron programmatically:

- Rust toolchain + Cargo required
- TTS models must be downloaded (`moron setup`)
- React UI must be pre-built (`packages/ui/dist/index.html`)
- Chromium must be available for frame capture
- FFmpeg must be installed
- Environment: `CLOUDFLARE_ACCOUNT_ID` / `CLOUDFLARE_API_TOKEN` not needed for
  moron itself, only for BTE's own deployment
