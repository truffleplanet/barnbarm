// TypeScript port of supertonic.core.UnicodeProcessor for browser inference.
// Mirrors the Python regex/normalization rules so token IDs match.

const EMOJI_RE =
  /[\u{1F600}-\u{1F64F}\u{1F300}-\u{1F5FF}\u{1F680}-\u{1F6FF}\u{1F700}-\u{1F77F}\u{1F780}-\u{1F7FF}\u{1F800}-\u{1F8FF}\u{1F900}-\u{1F9FF}\u{1FA00}-\u{1FA6F}\u{1FA70}-\u{1FAFF}☀-⛿✀-➿\u{1F1E6}-\u{1F1FF}]+/gu;

const SYMBOL_REPLACEMENTS: Record<string, string> = {
  "–": "-",
  "‑": "-",
  "—": "-",
  "¯": " ",
  _: " ",
  "“": '"',
  "”": '"',
  "‘": "'",
  "’": "'",
  "´": "'",
  "`": "'",
  "[": " ",
  "]": " ",
  "|": " ",
  "/": " ",
  "#": " ",
  "→": " ",
  "←": " ",
};

const SPECIAL_SYMBOLS_RE = /[♥☆♡©\\]/g;
const PUNCT_SPACING: Array<[RegExp, string]> = [
  [/ ,/g, ","],
  [/ \./g, "."],
  [/ !/g, "!"],
  [/ \?/g, "?"],
  [/ ;/g, ";"],
  [/ :/g, ":"],
  [/ '/g, "'"],
];
const DUP_QUOTES_RE = /(["'`])\1+/g;
const WS_RE = /\s+/g;
const ENDING_PUNCT_RE = /[.!?;:,'"')\]}…。」』】〉》›»]$/u;

const ABBREV: Array<[string, string]> = [
  ["@", " at "],
  ["e.g.,", "for example, "],
  ["i.e.,", "that is, "],
];

function replaceMap(text: string, map: Record<string, string>): string {
  let out = text;
  for (const [k, v] of Object.entries(map)) {
    out = out.split(k).join(v);
  }
  return out;
}

function preprocess(text: string, lang: string | null): string {
  let t = text.normalize("NFKD");
  t = t.replace(EMOJI_RE, "");
  t = replaceMap(t, SYMBOL_REPLACEMENTS);
  t = t.replace(SPECIAL_SYMBOLS_RE, "");
  for (const [a, b] of ABBREV) t = t.split(a).join(b);
  for (const [re, rep] of PUNCT_SPACING) t = t.replace(re, rep);
  t = t.replace(DUP_QUOTES_RE, "$1");
  t = t.replace(WS_RE, " ").trim();
  if (!ENDING_PUNCT_RE.test(t)) t += ".";
  if (lang) t = `<${lang}>${t}</${lang}>`;
  return t;
}

export interface TextFrontendResult {
  textIds: BigInt64Array; // shape [1, L]
  textMask: Float32Array; // shape [1, 1, L]
  length: number;
}

export class TextFrontend {
  // indexer[unicodeCodepoint] = tokenId, or -1 if unsupported.
  private readonly indexer: Int32Array;

  constructor(indexer: Int32Array) {
    this.indexer = indexer;
  }

  static fromJson(json: unknown): TextFrontend {
    if (!Array.isArray(json)) throw new Error("unicode_indexer.json must be an array");
    const arr = new Int32Array(json.length);
    for (let i = 0; i < json.length; i++) arr[i] = json[i] as number;
    return new TextFrontend(arr);
  }

  encode(text: string, lang: string | null = "ko"): TextFrontendResult {
    const processed = preprocess(text, lang);
    const chars = Array.from(processed);
    const len = chars.length;
    const textIds = new BigInt64Array(len);
    for (let i = 0; i < len; i++) {
      const cp = chars[i].codePointAt(0) ?? 0;
      const id = cp < this.indexer.length ? this.indexer[cp] : -1;
      if (id < 0) {
        throw new Error(`Unsupported character at position ${i}: U+${cp.toString(16)} (${chars[i]})`);
      }
      textIds[i] = BigInt(id);
    }
    const textMask = new Float32Array(len);
    textMask.fill(1);
    return { textIds, textMask, length: len };
  }
}
