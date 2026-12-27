import type { VisemeId } from '../types';

const ACCENT_MAP: Record<string, string> = {
  á: 'a', é: 'e', í: 'i', ó: 'o', ú: 'u', ü: 'u',
  à: 'a', è: 'e', ì: 'i', ò: 'o', ù: 'u',
};

const SPECIAL_WORDS: Record<string, string> = {
  voxti: 'voksti',
  voxtilabs: 'vokstilabs',
  iaxti: 'iaksti',
  sentrycore: 'sentrikor',
  sentry: 'sentri',
  software: 'sofwer',
  ai: 'ia',
  ia: 'ia',
  ok: 'okei',
};

export const VISEME_RELATIVE_WEIGHT: Record<VisemeId, number> = {
  REST: 1.0,
  A: 1.45,
  E: 1.32,
  I: 1.18,
  O: 1.40,
  U: 1.25,
  MBP: 0.78,
  FV: 0.85,
  TDN: 0.72,
  L: 0.75,
  R: 0.68,
  SZ: 0.92,
  CH: 0.95,
  KG: 0.72,
  J: 0.85,
  NY: 0.80,
  Y: 0.82,
};

export const VOWEL_VISEMES = new Set<VisemeId>(['A', 'E', 'I', 'O', 'U']);

function normChar(ch: string): string {
  return ACCENT_MAP[ch] ?? ch;
}

/** Convert a single Spanish word (es-CL seseo/yeísmo defaults) to viseme classes. */
export function wordToVisemes(raw: string): VisemeId[] {
  const cleaned = raw.toLowerCase().replace(/[^a-záéíóúüñ0-9]/g, '');
  if (!cleaned) return [];
  const w = SPECIAL_WORDS[cleaned] ?? cleaned;
  const out: VisemeId[] = [];
  let i = 0;

  while (i < w.length) {
    const ch = normChar(w[i]);
    const nx = i + 1 < w.length ? normChar(w[i + 1]) : '';
    const pair = ch + nx;

    if (pair === 'ch') { out.push('CH'); i += 2; continue; }
    if (pair === 'll') { out.push('Y'); i += 2; continue; }
    if (pair === 'rr') { out.push('R'); i += 2; continue; }
    if (pair === 'qu') { out.push('KG'); i += 2; continue; }
    if (pair === 'gu' && i + 2 < w.length && 'ei'.includes(normChar(w[i + 2]))) {
      out.push('KG'); i += 2; continue;
    }

    if (ch === 'h') { i += 1; continue; }
    if ('aeiou'.includes(ch)) out.push(ch.toUpperCase() as VisemeId);
    else if ('mbp'.includes(ch)) out.push('MBP');
    else if ('fv'.includes(ch)) out.push('FV');
    else if ('tdn'.includes(ch)) out.push('TDN');
    else if (ch === 'l') out.push('L');
    else if (ch === 'r') out.push('R');
    else if ('sz'.includes(ch)) out.push('SZ');
    else if (ch === 'c') out.push('ei'.includes(nx) ? 'SZ' : 'KG');
    else if (ch === 'g') out.push('ei'.includes(nx) ? 'J' : 'KG');
    else if ('kq'.includes(ch)) out.push('KG');
    else if (ch === 'j') out.push('J');
    else if (ch === 'ñ') out.push('NY');
    else if (ch === 'x') { out.push('KG'); out.push('SZ'); }
    else if (ch === 'y') out.push(i === w.length - 1 ? 'I' : 'Y');
    else if (ch === 'w') out.push('U');
    i += 1;
  }

  // Deduplicate adjacent identical consonants while preserving repeated vowels
  const dedup: VisemeId[] = [];
  for (const v of out) {
    if (dedup.length > 0 && dedup[dedup.length - 1] === v && !VOWEL_VISEMES.has(v)) continue;
    dedup.push(v);
  }
  return dedup;
}

/** Convert an arbitrary Spanish phrase/sentence into a viseme sequence. */
export function textToVisemes(text: string): VisemeId[] {
  const words = text.split(/\s+/).filter(Boolean);
  const out: VisemeId[] = [];
  for (const word of words) {
    out.push(...wordToVisemes(word));
  }
  return out;
}
