# GPT Image 2.6 via Images API

Run `catalog --features` for JSON examples and flag names. The commands below use the saved connection and model. Select the ID exposed by that provider with `--model` when needed. OpenAI publishes `gpt-image-2.6-flare` for rapid iteration and `gpt-image-2.6-sunburst` for detailed work. Proxies may expose other IDs and different access. [Model capabilities](https://developers.openai.com/api/docs/guides/image-generation)

| What to do | PowerShell arguments after `imagegen.ps1` |
| --- | --- |
| Animate a subject from text | `generate --gif --frame-count 6 --frame-duration-ms 200 --prompt "Paper windmill rotates in a loop" --out loop.gif` |
| Animate a still reference | `edit --reference still.png --gif --prompt "A breeze moves the branches, static camera" --out branches.gif` |
| Generate vector artwork | `generate --svg --prompt "Editable two-colour leaf icon" --out leaf.svg` |
| Direct changes with annotations | `edit --reference source.png --markup marks.png --prompt "Replace the marked label" --out edit.png` |
| Preserve pixels outside a mask | `edit --reference source.png --mask mask.png --mask-output preserve --prompt "Change the marked area" --out edit.png` |
| Export a transparent PNG | `generate --background transparent --format png --prompt "Isolated sticker" --out sticker.png` |
| Generate a small draft | `generate --quality low --complexity low --format jpeg --prompt "Rough product composition" --out draft.jpg` |
| Generate a detailed final | `generate --size 3840x2160 --quality max --complexity high --prompt "Detailed landscape" --out final.png` |
| Save three alternatives | `generate --n 3 --prompt "Three citrus label concepts" --out label.png` |
| Save progress images and the response | `generate --stream --partial-images 2 --previews previews --response render.sse --prompt "Poster" --out poster.png` |

- GIF supports 2–16 frames and a frame delay of 20–2000 ms on GPT Image 2.6. A six-frame loop at 200 ms per frame lasts 1.2 s. The prompt describes motion and the loop. The GIF route accepts still references through edits. Streaming, partial images, masks and compression are unavailable in this mode. [GIF settings](https://developers.openai.com/api/docs/guides/image-generation#generate-animated-gif-output)
- SVG generation produces one editable image per request. Use the generation endpoint and omit references, streaming and compression. [SVG settings](https://developers.openai.com/api/docs/guides/image-generation#generate-svg-output)
- Send the source image first and supply markup as a separate transparent PNG at the source's oriented dimensions. Place strokes, arrows or notes where the edit belongs. References and markup can be local files, URLs or file IDs on endpoints that accept those forms. Markup and masks are separate editing methods. [Edit API](https://developers.openai.com/api/reference/resources/images/methods/edit)
- Render quality and planning complexity are independent. Sunburst and Flare accept `low`, `medium`, `high`, `xhigh`, `max` and `auto` for quality, and `low`, `medium` and `high` for complexity. Use PNG or WebP for transparency and JPEG or WebP for adjustable compression. Send provider-specific fields through presets, profile parameters or `--set FIELD=JSON`. [Generation API](https://developers.openai.com/api/reference/resources/images/methods/generate)

When a proxy returns an access error for a mode, keep the exact provider response. CLIProxyAPI can forward the GIF request, and the upstream account determines access. [CLIProxyAPI maintainer explanation](https://github.com/router-for-me/CLIProxyAPI/issues/7290)

The published CLIProxyAPI Codex executor forwards `output_format` on its Images routes. Its forwarded field lists omit `frame_count`, `frame_duration_ms`, `complexity` and `markup`. Test those fields on the deployed version if they matter to the result. [CLIProxyAPI executor source](https://github.com/router-for-me/CLIProxyAPI/blob/main/internal/runtime/executor/codex_openai_images.go)

To use the same settings regularly, adapt [the example presets](../examples/gpt-image-2.6-presets.json) with your provider's model IDs. Use `--preset gif`, `--preset svg`, `--preset draft`, `--preset transparent` or `--preset final`. Run with your saved connection or pass the JSON path through `--config`. Presets apply to one-off calls and to pipeline steps.
