import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import poCatalogs from './vite-plugin-po'

// Ports du développement : configurables (start_services.sh transmet ses propres valeurs), par
// exemple quand un autre programme occupe déjà 8000 sur la machine.
// Anciens noms KLEPSYDRIX_* encore lus à défaut : un Vite lancé avant le changement de nom les porte
// toujours, et se relance de lui-même quand ce fichier change.
const backendPort = process.env.SKOLASTIX_BACKEND_PORT || process.env.KLEPSYDRIX_BACKEND_PORT || '8000'
const frontendPort = Number(process.env.SKOLASTIX_FRONTEND_PORT || process.env.KLEPSYDRIX_FRONTEND_PORT || '3000')

// https://vitejs.dev/config/
export default defineConfig({
  plugins: [vue(), poCatalogs()],
  // Identifiant de la compilation (architecture.md § 32.D) : porté par l'adresse du service worker
  // (`/sw.js?build=…`), il fait installer un nouveau service worker à chaque version, qui vide les
  // caches de la précédente.
  define: {
    __SKOLASTIX_BUILD_ID__: JSON.stringify(Date.now().toString(36)),
  },
  // Pré-regroupement des dépendances (développement seulement) : au démarrage, Vite ne parcourt
  // que les imports atteignables depuis index.html sans passer par un import() dynamique. Une
  // bibliothèque importée uniquement depuis un écran ou un widget chargé à la demande est alors
  // découverte en cours de route : Vite refait tout le regroupement, change son empreinte
  // (`?v=…`) et recharge la page, ce qui fait échouer les modules en cours de téléchargement
  // (« Échec du chargement pour le module… », NetworkError). On la déclare donc ici d'avance.
  optimizeDeps: {
    include: ['@floating-ui/dom'],
  },
  server: {
    port: frontendPort,
    proxy: {
      '/api': {
        target: `http://localhost:${backendPort}`,
        // `changeOrigin: false` (défaut de http-proxy, rendu explicite ici) : l'en-tête `Host`
        // reçu par le navigateur est transmis TEL QUEL au backend, au lieu d'être réécrit en
        // `localhost:8000`.
        //
        // Ce n'est pas un détail de confort. Deux mécanismes du backend lisent cet en-tête :
        // - `core/csrf.py` autorise l'origine de l'application elle-même, reconstruite depuis
        //   `Host` — avec la réécriture, toute écriture depuis une autre adresse que localhost
        //   (accès à la VM depuis la machine hôte, poste d'un collègue sur le réseau) partait en
        //   403 CROSS_ORIGIN_REFUSED, les lectures passant : symptôme déroutant s'il en est ;
        // - `auth_endpoints.py::oidc_login` construit le `redirect_uri` avec `request.url_for()`,
        //   donc depuis ce même `Host` : réécrit, il renvoyait le fournisseur d'identité vers
        //   `localhost:8000`, injoignable pour tout navigateur qui n'est pas sur la machine.
        //
        // Sans effet en production, où ce proxy n'existe pas (`vite build` ne produit que des
        // fichiers statiques, le relais de `/api` étant assuré par le reverse proxy — voir
        // architecture.md §20.C) : ce réglage aligne simplement le développement sur le
        // comportement d'un proxy correctement configuré, qui préserve `Host`.
        changeOrigin: false,
      }
    }
  },
  build: {
    rollupOptions: {
      output: {
        manualChunks: {
          'vendor': ['vue', 'vue3-swatches']
        }
      }
    }
  }
})
