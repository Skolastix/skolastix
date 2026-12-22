import { ref, type Ref } from 'vue';

/**
 * Instance de démonstration publique (`demo_instance: true` dans instance.yaml, voir
 * specs/architecture.md §27.I) : bandeau d'avertissement, liens de mot de passe masqués.
 *
 * Le réglage vient de `GET /api/ui/language`, route publique : il est connu dès l'écran de connexion.
 * Une seule requête par chargement de page, partagée par tous les composants qui le demandent.
 */
const demoInstance = ref(false);
let loading: Promise<void> | null = null;

export function useDemoInstance(): Ref<boolean> {
  if (!loading) {
    loading = fetch('/api/ui/language')
      .then((response) => (response.ok ? response.json() : null))
      .then((answer) => { demoInstance.value = answer?.demo_instance === true; })
      .catch(() => { /* réglage inconnu : comportement ordinaire */ });
  }
  return demoInstance;
}
