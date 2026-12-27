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
  www: 'uve doble uve doble uve doble',
  cl: 'se ele',
  ai: 'ia',
  ia: 'ia',
  ok: 'okei',
};

const ONES = ['', 'uno', 'dos', 'tres', 'cuatro', 'cinco', 'seis', 'siete', 'ocho', 'nueve',
  'diez', 'once', 'doce', 'trece', 'catorce', 'quince', 'dieciseis', 'diecisiete', 'dieciocho', 'diecinueve',
  'veinte', 'veintiuno', 'veintidos', 'veintitres', 'veinticuatro', 'veinticinco', 'veintiseis', 'veintisiete', 'veintiocho', 'veintinueve'];
const TENS = ['', '', 'veinte', 'treinta', 'cuarenta', 'cincuenta', 'sesenta', 'setenta', 'ochenta', 'noventa'];
const HUNDREDS = ['', 'ciento', 'doscientos', 'trescientos', 'cuatrocientos', 'quinientos', 'seiscientos', 'setecientos', 'ochocientos', 'novecientos'];

function numberToSpanishWords(numStr: string): string {
  const digits = numStr.replace(/\D/g, '');
  if (!digits) return '';
  if (digits.length > 4 || (digits.length > 1 && digits.startsWith('0'))) {
    return digits.split('').map((d) => (d === '0' ? 'cero' : ONES[Number(d)])).join(' ');
  }
  const n = Number(digits);
  if (n === 0) return 'cero';
  if (n < 30) return ONES[n];
  if (n < 100) {
    const t = Math.floor(n / 10);
    const o = n % 10;
    return o === 0 ? TENS[t] : `${TENS[t]} y ${ONES[o]}`;
  }
  if (n === 100) return 'cien';
  if (n < 1000) {
    const h = Math.floor(n / 100);
    const r = n % 100;
    return r === 0 ? HUNDREDS[h] : `${HUNDREDS[h]} ${numberToSpanishWords(String(r))}`;
  }
  const th = Math.floor(n / 1000);
  const r = n % 1000;
  const prefix = th === 1 ? 'mil' : `${ONES[th]} mil`;
  return r === 0 ? prefix : `${prefix} ${numberToSpanishWords(String(r))}`;
}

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
  const lowered = raw.toLowerCase();
  // Expand domain names / URLs cleanly (e.g. iaxti.cl, sentry.voxtilabs.cl)
  if (/^[a-z0-9-]+\.[a-z0-9.-]+/.test(lowered) && !/^\d+\.\d+$/.test(lowered)) {
    const stripped = lowered.replace(/^https?:\/\//, '').replace(/\/+$/, '');
    const parts = stripped.split(/[./]+/).filter(Boolean);
    const expanded: VisemeId[] = [];
    parts.forEach((p, idx) => {
      if (idx > 0) expanded.push(...wordToVisemes('punto'));
      expanded.push(...wordToVisemes(p));
    });
    return expanded;
  }

  const cleaned = lowered.replace(/[^a-záéíóúüñ0-9]/g, '');
  if (!cleaned) return [];
  if (/^\d+$/.test(cleaned)) {
    return numberToSpanishWords(cleaned)
      .split(/\s+/)
      .filter(Boolean)
      .flatMap((part) => wordToVisemes(part));
  }
  const w = SPECIAL_WORDS[cleaned] ?? cleaned;
  if (w.includes(' ')) {
    return w.split(/\s+/).filter(Boolean).flatMap((part) => wordToVisemes(part));
  }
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
