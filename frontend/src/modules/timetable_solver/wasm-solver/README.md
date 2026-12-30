# `wasm-solver/pkg/` — binaire WASM du solveur (SolverForge), gitignoré

Régénéré, jamais écrit à la main — par `install.sh`, ou directement par
`backend/app/modules/timetable_solver/models/solverforge_engine/rust/build_solverforge.sh --wasm`, qui enchaîne :

```bash
cd backend/app/modules/timetable_solver/models/solverforge_engine/rust
CARGO_PROFILE_DEV_DEBUG=0 cargo build --release --target wasm32-unknown-unknown -p klepsydrix_solver_wasm
wasm-bindgen target/wasm32-unknown-unknown/release/klepsydrix_solver_wasm.wasm \
  --target web --out-dir ../../../../../../../frontend/src/modules/timetable_solver/wasm-solver/pkg --out-name klepsydrix_solver_wasm
```

Consommé par les Web Workers du module frontend `timetable_solver` (`workers/solver.worker.js`
pour les résolutions, `workers/heatmap.worker.js` pour l'aide au placement et le score de la grille) — voir `plan_migration_multi_solver.md` §5.x pour l'architecture complète
(mode client/serveur, endpoints génériques `/api/solver/*`).

Le glue JS généré par `wasm-bindgen --target web` résout lui-même le chemin du `.wasm` via
`new URL('klepsydrix_solver_wasm_bg.wasm', import.meta.url)` — Vite gère ce motif nativement
(content-hash inclus, voir plan §5.6), aucun plugin wasm supplémentaire n'est nécessaire.
