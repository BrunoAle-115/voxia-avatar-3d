import { describe, it, expect } from 'vitest';
import { BlendshapeMixer } from '../src/facial/BlendshapeMixer';

describe('BlendshapeMixer', () => {
  it('clamps mouthClose to jawOpen to prevent lip inversion on bilabials', () => {
    const mixer = new BlendshapeMixer();
    mixer.setLayer('viseme', { jawOpen: 0.02, mouthClose: 0.94, mouthPressLeft: 0.45 }, { mode: 'override', priority: 30 });
    const out = mixer.evaluate();
    expect(out.mouthClose).toBeCloseTo(0.02, 5);
    expect(out.jawOpen).toBeCloseTo(0.02, 5);
    expect(out.mouthPressLeft).toBeCloseTo(0.45, 5);
  });

  it('preserves mouthClose when jawOpen is greater than or equal to mouthClose', () => {
    const mixer = new BlendshapeMixer();
    mixer.setLayer('viseme', { jawOpen: 0.8, mouthClose: 0.5 }, { mode: 'override', priority: 30 });
    const out = mixer.evaluate();
    expect(out.mouthClose).toBeCloseTo(0.5, 5);
    expect(out.jawOpen).toBeCloseTo(0.8, 5);
  });
});
