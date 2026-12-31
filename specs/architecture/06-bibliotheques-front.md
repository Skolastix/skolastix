[Architecture technique](../architecture.md) › § 6

## 6. Bibliothèques Frontend Tierces Adoptées

Pour ne pas réinventer la roue, certains composants UI standard sont délégués à des bibliothèques spécialisées et légères, intégrées via `npm`.

### A. Sélecteur de couleurs par palette : composant maison (`ColorSwatchPicker.vue`)

| Attribut | Valeur |
|---|---|
| **Composant** | `frontend/src/components/ColorSwatchPicker.vue` (maison, sans bibliothèque) |
| **Usage** | Sélection d'une couleur dans une palette finie prédéfinie, ou saisie hexadécimale |
| **Utilisé dans** | `GenericListRow.vue` (cellule éditable en ligne), `GenericForm.vue` (champ de formulaire) |

Le sélecteur a d'abord adapté le paquet `vue3-swatches`, puis a été réécrit en composant maison
(palette, navigation au clavier, `aria-pressed`, fenêtre placée par Floating UI). Le paquet,
devenu inutile mais toujours déclaré dans `package.json` et dans le découpage `vendor` de
`vite.config.ts`, a été retiré le 2026-12-30 (audit d'architecture
[FRONT-6](../archive/audit_architecture.md#front-6), point 4) ; `knip` (§ 9.M) signale désormais toute
dépendance inutilisée.

```
frontend/src/components/
└── ColorSwatchPicker.vue   ← sélecteur maison (palette finie, saisie hexadécimale, v-model)
```
