import { execFileSync } from 'node:child_process';
import { existsSync } from 'node:fs';
import { resolve } from 'node:path';

const jobs = [
  {
    name: 'headset_assembly',
    src: 'assets/props/headset_assembly.sculta',
    glb: 'assets/props/headset_assembly.glb',
    png: 'assets/props/headset_preview.png',
    unit: 'mm',
  },
  {
    name: 'badge_assembly',
    src: 'assets/props/badge_assembly.sculta',
    glb: 'assets/props/badge_assembly.glb',
    png: 'assets/props/badge_preview.png',
    unit: 'mm',
  },
];

for (const job of jobs) {
  if (!existsSync(resolve(process.cwd(), job.src))) {
    throw new Error(`Missing Sculta script: ${job.src}`);
  }
  console.log(`[sculta] Building ${job.name}...`);
  const out = execFileSync(
    process.platform === 'win32' ? 'npx.cmd' : 'npx',
    [
      '-y', 'sculta-3d', 'eval',
      '--strict',
      '--scene',
      '--unit', job.unit,
      '--out', job.glb,
      '--render', job.png,
      '--view', 'quad',
      '--size', '640',
      '--json',
      job.src,
    ],
    { encoding: 'utf8', shell: process.platform === 'win32' }
  );
  console.log(out.trim());
}
console.log('[sculta] All hard-surface props built and verified watertight.');
