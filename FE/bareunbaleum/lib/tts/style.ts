// Voice style loader — mirrors supertonic.loader.load_voice_style_from_json_file.

export interface StyleTensor {
  data: Float32Array;
  dims: readonly number[];
}

export interface VoiceStyle {
  ttl: StyleTensor;
  dp: StyleTensor;
}

interface RawTensor {
  dims: number[];
  data: unknown;
}

function flatten(value: unknown, out: number[]): void {
  if (Array.isArray(value)) {
    for (const item of value) flatten(item, out);
  } else if (typeof value === "number") {
    out.push(value);
  } else {
    throw new Error(`Non-numeric value in voice style: ${typeof value}`);
  }
}

function toStyleTensor(raw: RawTensor): StyleTensor {
  if (!raw || !Array.isArray(raw.dims)) {
    throw new Error("Voice style entry missing 'dims'");
  }
  const flat: number[] = [];
  flatten(raw.data, flat);
  const expected = raw.dims.reduce((a, b) => a * b, 1);
  if (flat.length !== expected) {
    throw new Error(
      `Voice style size mismatch: data has ${flat.length} elements, dims ${raw.dims.join("×")} expects ${expected}`,
    );
  }
  return { data: Float32Array.from(flat), dims: raw.dims };
}

export function parseVoiceStyle(json: unknown): VoiceStyle {
  const obj = json as { style_ttl?: RawTensor; style_dp?: RawTensor };
  if (!obj?.style_ttl || !obj?.style_dp) {
    throw new Error("Voice style JSON missing style_ttl/style_dp");
  }
  return {
    ttl: toStyleTensor(obj.style_ttl),
    dp: toStyleTensor(obj.style_dp),
  };
}
