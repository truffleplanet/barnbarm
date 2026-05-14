# Supertonic-2 model assets

Files in this directory are gitignored. Populate with:

```bash
pnpm tts:download
```

Sources (Hugging Face `Supertone/supertonic-2`):

- `onnx/duration_predictor.onnx` (1.5 MB)
- `onnx/text_encoder.onnx` (27 MB)
- `onnx/vector_estimator.onnx` (132 MB)
- `onnx/vocoder.onnx` (101 MB)
- `onnx/tts.json` (model config)
- `onnx/unicode_indexer.json` (262 KB)
- `voice_styles/F2.json`, `voice_styles/M1.json` (~420 KB each)

License: OpenRAIL-M — see upstream `LICENSE` before shipping commercially.

For production, host these on a CDN and set the asset base on the client
(see `lib/tts/engine.ts`).
