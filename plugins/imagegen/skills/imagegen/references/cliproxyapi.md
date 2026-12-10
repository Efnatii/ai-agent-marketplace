# CLIProxyAPI Images via curl

Use this reference for the GPT Image 2.6 backend. The examples use PowerShell and
`curl.exe`. The reusable [proxy_image.py](../scripts/proxy_image.py) makes all
HTTP requests through curl.

## Connection

- The default base URL is `http://127.0.0.1:8317/v1`. Override it with
  `CLIPROXYAPI_BASE_URL` or `--base-url`.
- Set `CLIPROXYAPI_API_KEY` to a CLIProxyAPI **client access key**. If unset, the
  helper can use the first `access.api-keys` entry in `~/config.yaml` or
  `CLIPROXYAPI_CONFIG_PATH` for a matching loopback port. This option uses PyYAML.
- Pass the requested model ID unchanged. The default is `gpt-image-2.6`;
  `gpt-image-2.6-flare` and `gpt-image-2.6-sunburst` are also available as choices.
  Override the helper default with `CLIPROXYAPI_IMAGE_MODEL`.
- An Images handler can recognize an ID before a provider account is registered
  for it. For `unknown provider for model`, check `oauth.excluded-models.codex`,
  credential-specific exclusions and whether the running proxy has reloaded its
  config. A live Images request verifies upstream access.

## Capability map

| Intent | Route and request |
| --- | --- |
| Text to image | `POST /v1/images/generations` with JSON `model` and `prompt`. |
| Edit, style reference, reference-based generation, compositing | `POST /v1/images/edits`. Use multipart `image[]` per local input, or JSON `images: [{"image_url": "..."}]` for HTTPS and data URLs. Describe each input's role in the prompt. |
| Inpainting or region edits | Add multipart `mask` or JSON `mask: {"image_url": "..."}`. Use a PNG alpha mask sized to the first image. Transparent pixels indicate the editable region. |
| Size, quality and format | Use `size`, `quality`, `output_format`, and for JPEG/WebP, `output_compression` where supported. Start with `1024x1024` and `low` for drafts. |
| Transparent or opaque output | Request `background` where supported. Use PNG or WebP for alpha and inspect the result. If the model rejects transparency, surface the limitation before changing backend. |
| Fidelity and provider options | Pass supported fields via `--set FIELD=JSON` or raw JSON. Examples include edit-only `input_fidelity`, `moderation`, and `background`. Values and constraints depend on the upstream route. |
| Variants | Use `n` if supported and count the final results. Use separate requests for distinct prompts. |
| Streaming | Use `stream: true` and optionally `partial_images`. Handle SSE errors even after HTTP 200. Partial frames are previews. |

Expect `data[].b64_json` for ordinary results. The helper also decodes data URLs.
With `--download-urls` it fetches HTTPS result URLs separately without the proxy
key. Omit `response_format` unless the route documents it. Use multipart or
`image_url` when the route has no Files API support.

Check the actual pixel dimensions, number of results and alpha when these are
requirements. During a live smoke test through CLIProxyAPI 8.1.5, a request for
`1024x1024` returned `1536x1024` on the default and Flare model generations
and `1254x1254` on a Sunburst edit. The Flare stream produced a completed
frame without a partial frame even when `partial_images` was set to 1.
A default-model request for transparent WebP with `n=2` returned one
transparent PNG. The helper preserves the original bytes and reports the actual
filename with the corresponding extension.

## Helper examples

```powershell
# Set $skillDir to the directory containing this skill's SKILL.md.
$cli = Join-Path $skillDir 'scripts/imagegen.ps1'

& $cli generate --profile cliproxyapi --model gpt-image-2.6-flare --prompt 'Editorial still life with a blue ceramic mug.' --quality low --size 1024x1024 --out .\outputs\mug.png

# Target first. Specify which parts to preserve and which image supplies the style.
& $cli edit --profile cliproxyapi --model gpt-image-2.6 --image '.\work\product with space.png' --image .\work\style.jpg --mask .\work\region.png --prompt 'Change the masked background of image 1 to the style of image 2. Keep the product intact.' --out .\outputs\product-edited.png

# Set $referenceUrl to an actual HTTPS image URL. The local file is encoded as a data URL.
& $cli edit --profile cliproxyapi --model gpt-image-2.6-sunburst --image .\work\product.png --image $referenceUrl --json --prompt-file .\work\edit-prompt.txt --out .\outputs\product-variant.png

& $cli generate --profile cliproxyapi --prompt 'A gouache illustration of a quiet reading nook.' --stream --partial-images 2 --previews .\work\preview --response .\work\reading.sse --out .\outputs\reading.png

& $cli generate --profile cliproxyapi --prompt 'White ceramic on dark slate.' --format jpeg --set 'output_compression=85' --out .\outputs\ceramic.jpg

# Pass a custom JSON body with an explicit model and prompt.
& $cli request --profile cliproxyapi --endpoint edits --body .\work\request.json --out .\outputs\custom.png
```

Request transparency with `--set 'background="transparent"'` if the model
supports it. Use `request` to pass nested fields or the exact payload unchanged.
Give each run a new filename. Keep optional request, response and preview files
with the project's scratch data.

For multiple distinct assets, iterate over prompt files:

```powershell
Get-ChildItem -LiteralPath .\work\prompts -Filter '*.txt' | ForEach-Object {
  $out = Join-Path .\outputs ($_.BaseName + '.png')
  & $cli generate --profile cliproxyapi --prompt-file $_.FullName --out $out
  if ($LASTEXITCODE -ne 0) { throw "Image generation failed for $($_.Name)" }
}
```

## Raw curl examples

Set the CLIProxyAPI key in the shell. Passing the auth header on stdin keeps the
key out of curl's command-line arguments.

```powershell
if (-not $env:CLIPROXYAPI_API_KEY) { throw 'Set CLIPROXYAPI_API_KEY in your shell' }
$base = $env:CLIPROXYAPI_BASE_URL
if (-not $base) { $base = 'http://127.0.0.1:8317/v1' }
$base = $base.TrimEnd('/')
if (-not $base.EndsWith('/v1')) { $base += '/v1' }
$auth = "Authorization: Bearer $env:CLIPROXYAPI_API_KEY"
New-Item -ItemType Directory -Path .\work, .\outputs -Force | Out-Null
$auth | curl.exe -q -sS --fail-with-body --header '@-' "$base/models"

$payload = @{
  model = 'gpt-image-2.6-flare'
  prompt = 'Studio photograph of an amber glass bottle. No text.'
  size = '1024x1024'
  quality = 'low'
  output_format = 'png'
}
$path = Join-Path (Get-Location) 'work/generate.json'
[IO.File]::WriteAllText($path, ($payload | ConvertTo-Json -Depth 8 -Compress))
$request = @('--header', 'Content-Type: application/json', '--data-binary', '@work/generate.json')
$auth | curl.exe -q -sS --fail-with-body --header '@-' @request --output work/generated.json "$base/images/generations"
if ($LASTEXITCODE -ne 0) { throw 'Generation failed. Inspect work/generated.json.' }

$edit = @(
  '--form-string', 'model=gpt-image-2.6-sunburst',
  '--form-string', 'prompt=Edit only the masked area of image 1 using image 2 for style.',
  '--form', 'image[]=@work/target.png;type=image/png',
  '--form', 'image[]=@work/style.jpg;type=image/jpeg',
  '--form', 'mask=@work/mask.png;type=image/png',
  '--form-string', 'output_format=png'
)
$auth | curl.exe -q -sS --fail-with-body --header '@-' @edit --output work/edited.json "$base/images/edits"
if ($LASTEXITCODE -ne 0) { throw 'Edit failed. Inspect work/edited.json.' }

$result = Get-Content -Raw -LiteralPath work/generated.json | ConvertFrom-Json
$bytes = [Convert]::FromBase64String($result.data[0].b64_json)
$file = [IO.File]::Open((Join-Path (Get-Location) 'outputs/bottle.png'), 'CreateNew')
try { $file.Write($bytes, 0, $bytes.Length) } finally { $file.Dispose() }

# Inspect raw SSE in a file. Use the helper to save completed and partial images.
$payload.stream = $true
$payload.partial_images = 2
[IO.File]::WriteAllText($path, ($payload | ConvertTo-Json -Depth 8 -Compress))
$auth | curl.exe -q -sS --no-buffer --fail-with-body --header '@-' @request --output work/generation.sse "$base/images/generations"
```

For Bash, use `printf 'Authorization: Bearer %s\n' "$CLIPROXYAPI_API_KEY" | curl --header @- …`.
Keep TLS verification enabled and omit verbose curl traces when authenticating.

## Troubleshooting

- `401` typically calls for checking the local client key. An upstream `401`
  or `403` can also indicate an access issue on the routed credential.
- `404` on both image routes calls for checking the base URL and
  `multimedia.disable-image-generation`.
- For `400` on an optional field, check what the selected model accepts.
  Remove a field only when it is incidental to the requested output.
- For `429`, check quota or rate limits. A timeout after submission can leave
  the generation running, so avoid automatic retries after a timeout.

## Sources

- [CLIProxyAPI Images handler](https://github.com/router-for-me/CLIProxyAPI/blob/v8.1.5/sdk/api/handlers/openai/openai_images_handlers.go)
- [CLIProxyAPI Codex image executor](https://github.com/router-for-me/CLIProxyAPI/blob/v8.1.5/internal/runtime/executor/codex_openai_images.go)
- [OpenAI Images API shape](https://developers.openai.com/api/reference/resources/images)
