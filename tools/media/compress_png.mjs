// Appelé par les scripts de capture (frontend/scripts/doc-screenshots/lib.mjs, specs/**/capture.mjs)
// sur les PNG qu'ils viennent d'écrire : compression sans perte visible par
// tools/media/compress_png.py (audit d'architecture, TRANS-2 point 2 ; voir ce fichier pour la
// méthode et ses garde-fous). Python du back (backend/.venv), qui a déjà Pillow.
// Sans cet environnement, la capture reste écrite telle quelle, avec un avertissement : la
// compression ne doit jamais faire échouer une capture.
import { spawnSync } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const REPO_ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..');
const SCRIPT = path.join(REPO_ROOT, 'tools/media/compress_png.py');
const PYTHON = [
  process.env.SKOLASTIX_PYTHON,
  path.join(REPO_ROOT, 'backend/.venv/bin/python'),
  path.join(REPO_ROOT, 'backend/.venv/Scripts/python.exe'),
].find((candidate) => candidate && fs.existsSync(candidate));

/** Compresse les fichiers PNG ou dossiers donnés ; ne lève jamais. */
export function compressPngs(...targets) {
  const paths = targets.flat().filter(Boolean);
  if (!paths.length) return;
  if (!PYTHON) {
    console.warn('⚠️  Captures non compressées : backend/.venv introuvable (voir tools/media/compress_png.py).');
    return;
  }
  const result = spawnSync(PYTHON, [SCRIPT, ...paths], { stdio: 'inherit' });
  if (result.status !== 0) console.warn('⚠️  Compression des captures en échec : images gardées telles quelles.');
}
