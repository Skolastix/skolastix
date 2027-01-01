// Harnais du test de parité du score (test_wasm_score_parity.py) : exécute sous Node le binaire WASM
// du navigateur, comme le Worker de la heatmap (workers/heatmap.worker.js) — conversion du problème
// brut, puis `course_placement_score` avec les surcharges. Entrée (stdin) : `{ raw, overrides }` ;
// sortie (stdout) : le JSON de `ScoreDetail`.
//   node wasm_score_harness.mjs <dossier du paquet WASM>
import fs from 'node:fs';
import path from 'node:path';
import { pathToFileURL } from 'node:url';

const pkgDir = process.argv[2];
const wasm = await import(pathToFileURL(path.join(pkgDir, 'klepsydrix_solver_wasm.js')).href);
wasm.initSync({ module: fs.readFileSync(path.join(pkgDir, 'klepsydrix_solver_wasm_bg.wasm')) });

const { raw, overrides } = JSON.parse(fs.readFileSync(0, 'utf8'));
const schedule = wasm.course_placement_schedule_from_raw(JSON.stringify(raw));
process.stdout.write(wasm.course_placement_score(schedule, JSON.stringify(overrides)));
