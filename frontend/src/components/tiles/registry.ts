// Types de tuiles du tableau de bord (panneau GenericDashboard, architecture.md § 28.Q) : les quatre
// du socle, puis ceux qu'un module déclare sous la clé `tiles` de son dossier miroir
// (modules/registry.ts). Même principe que le registre des widgets de champ (../widgets/registry.ts).
//
// Contrat commun d'une tuile : props { tile, records, context? } — `records` : les enregistrements de
// sa ressource, déjà chargés et filtrés par les droits ; `context` : ce que le panneau a calculé pour
// elle (état d'une étape, nombre d'un point à traiter, lien cliquable…). Émission `open(domain)` pour
// ouvrir l'écran de la tuile filtré sur ce domaine. Une tuile n'appelle jamais le serveur.
import type { Component } from 'vue';
import StepTile from './StepTile.vue';
import CounterTile from './CounterTile.vue';
import DonutTile from './DonutTile.vue';
import StatsTile from './StatsTile.vue';
import { getModuleTile } from '../../modules/registry';

const CORE_TILES: Record<string, Component> = {
  step: StepTile,
  counter: CounterTile,
  donut: DonutTile,
  stats: StatsTile,
};

/** Composant d'un type de tuile, ou null s'il est inconnu (la tuile s'affiche alors en erreur). */
export function tileComponent(type: string | undefined): Component | null {
  if (!type) return null;
  return CORE_TILES[type] || getModuleTile(type);
}
