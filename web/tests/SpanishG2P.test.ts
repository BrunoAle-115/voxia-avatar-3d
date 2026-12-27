import { describe, expect, it } from 'vitest';
import { textToVisemes, wordToVisemes } from '../src/lipsync/SpanishG2P';

describe('SpanishG2P (es-CL)', () => {
  it('handles brand names cleanly', () => {
    const vox = wordToVisemes('VoxTi');
    expect(vox[0]).toBe('FV');
    expect(vox).toContain('O');
    expect(vox).toContain('I');

    const iaxti = wordToVisemes('IAxTi');
    expect(iaxti).toContain('I');
    expect(iaxti).toContain('A');
    expect(iaxti).toContain('KG');
    expect(iaxti).toContain('SZ');
  });

  it('applies Spanish digraphs and silent h', () => {
    expect(wordToVisemes('hola')).toEqual(['O', 'L', 'A']);
    expect(wordToVisemes('llave')).toEqual(['Y', 'A', 'FV', 'E']);
    expect(wordToVisemes('chile')).toEqual(['CH', 'I', 'L', 'E']);
  });

  it('handles seseo for c/z before e/i', () => {
    expect(wordToVisemes('hacer')).toEqual(['A', 'SZ', 'E', 'R']);
    expect(wordToVisemes('casa')).toEqual(['KG', 'A', 'SZ', 'A']);
  });

  it('ignores empty punctuation safely', () => {
    expect(textToVisemes('  ... !!! ')).toEqual([]);
  });

  it('expands Spanish numbers and URLs instead of dropping them silently', () => {
    const year = wordToVisemes('2025');
    expect(year.length).toBeGreaterThan(4);
    expect(year).toContain('I'); // mil / veinticinco
    expect(wordToVisemes('0')).toContain('SZ'); // cero

    const url = wordToVisemes('iaxti.cl');
    expect(url).toContain('MBP'); // punto
    expect(url).toContain('L');   // ele
    const fullUrl = wordToVisemes('https://sentry.voxtilabs.cl/');
    expect(fullUrl.length).toBeGreaterThan(10);
  });
});
