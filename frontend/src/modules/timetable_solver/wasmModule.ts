// Moteur WebAssembly compilé UNE fois par page (audit d'architecture FRONT-6 point 5, architecture.md
// § 26.I) et transmis à chaque Worker qui en a besoin (calcul, aide au placement et score).
//
// Compiler et instancier sont deux choses distinctes : le module compilé (`WebAssembly.Module`) est le
// code machine du moteur, de taille fixe ; l'instance, c'est ce module en marche, avec sa mémoire de
// travail, qui grandit avec le calcul et ne rétrécit jamais. Chaque Worker de calcul reste donc créé
// pour une passe et terminé ensuite (sa mémoire est rendue au système), mais il INSTANCIE le module
// déjà compilé, ce qui est presque immédiat, au lieu de recompiler 9,6 Mo de WebAssembly. Le module
// se transmet aux Workers par `postMessage` ; chacun appelle `init({ module_or_path: module })`.
//
// `compileStreaming` compile pendant le téléchargement, sans figer l'interface ; il exige le type
// `application/wasm`, que le serveur sert (spa.py). À défaut (type absent, navigateur ancien), la
// compilation se fait après le téléchargement complet. En cas d'échec, les Workers compilent leur
// propre copie, comme avant.
let compiled: Promise<WebAssembly.Module> | null = null;

function wasmUrl(): URL {
  return new URL('./wasm-solver/pkg/klepsydrix_solver_wasm_bg.wasm', import.meta.url);
}

async function compile(): Promise<WebAssembly.Module> {
  const url = wasmUrl();
  if (typeof WebAssembly.compileStreaming === 'function') {
    try {
      return await WebAssembly.compileStreaming(fetch(url));
    } catch {
      // Type MIME absent ou compilation en flux refusée : compilation après téléchargement.
    }
  }
  const response = await fetch(url);
  if (!response.ok) throw new Error(`WASM ${response.status}`);
  return WebAssembly.compile(await response.arrayBuffer());
}

/** Le moteur compilé pour toute la durée de la page ; `null` s'il n'a pas pu l'être. */
export async function compiledSolverModule(): Promise<WebAssembly.Module | null> {
  if (typeof WebAssembly === 'undefined' || typeof fetch !== 'function') return null;
  compiled ??= compile();
  try {
    return await compiled;
  } catch {
    compiled = null; // nouvel essai au prochain besoin
    return null;
  }
}

/** Crée un Worker (`create` : l'expression `new Worker(new URL(…, import.meta.url))` écrite telle
 *  quelle chez l'appelant, seule forme que Vite sait empaqueter) et lui transmet le moteur compilé,
 *  avant tout autre message. */
export async function createEngineWorker(create: () => Worker): Promise<Worker> {
  const module = await compiledSolverModule();
  const worker = create();
  worker.postMessage({ type: 'init', module });
  return worker;
}
