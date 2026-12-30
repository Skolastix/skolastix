// Types de l'API (audit d'architecture SEP-3, architecture.md § 5.J) : GÉNÉRÉS depuis le contrat du
// serveur (api.generated.ts, `npm run api:types`), jamais écrits à la main. Ce module ne fait que les
// nommer pour l'interface.
import type { components } from './api.generated';

/** Un schéma du contrat, par son nom (`SolverResultBody`, `teachers_ReadPayload`…). */
export type ApiSchema<Name extends keyof components['schemas']> = components['schemas'][Name];

/** Enregistrement d'une ressource typée (`TYPED_RESOURCES`, backend/app/core/api/contract.py), tel
 *  que la route générique le renvoie. */
export type ReadRecord<Resource extends string> = `${Resource}_ReadPayload` extends keyof components['schemas']
  ? components['schemas'][`${Resource}_ReadPayload`]
  : never;

/**
 * Champs qu'une lecture fournit toujours, quoique facultatifs dans le schéma (une relation lue par la
 * projection `grid` est une liste, jamais absente ni `null`) : obligatoires et non nuls. À n'employer
 * que pour une lecture qui les demande.
 */
export type Present<T, K extends keyof T> = Omit<T, K> & { [P in K]-?: NonNullable<T[P]> };

/** Champs qu'une lecture fournit toujours, quoique facultatifs dans le schéma, et qui peuvent valoir
 *  `null` (le créneau d'un cours non placé) : obligatoires, `null` compris. */
export type Provided<T, K extends keyof T> = Omit<T, K> & { [P in K]-?: Exclude<T[P], undefined> };
