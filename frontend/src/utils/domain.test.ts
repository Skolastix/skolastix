/**
 * Domaine de filtre façon Odoo (domain.ts) — évaluation d'un arbre ET/OU contre un item déjà
 * aplati, et les conversions arbre <-> notation préfixée qui alimentent le constructeur visuel
 * (GenericListDomainGroupEditor.vue). C'est la seule partie de la refonte du filtrage qui puisse
 * silencieusement montrer/cacher les mauvaises lignes si la logique est fausse — jsdom n'apporte
 * rien ici, tout est pur.
 */
import { describe, it, expect } from 'vitest';
import { evaluateDomain, domainTreeToPrefix, prefixToDomainTree, appendConditionWithAnd, isFieldFilterableInDomain, asFilterField, type DomainNode, type DomainGroupNode, type DomainConditionNode, type DomainContext } from './domain';

describe('evaluateDomain', () => {
  it('retourne true pour un domaine vide (aucun filtre actif)', () => {
    expect(evaluateDomain({ a: 1 }, [])).toBe(true);
    expect(evaluateDomain({ a: 1 }, null)).toBe(true);
  });

  it('évalue une simple égalité', () => {
    expect(evaluateDomain({ status: 'actif' }, [['status', '=', 'actif']])).toBe(true);
    expect(evaluateDomain({ status: 'inactif' }, [['status', '=', 'actif']])).toBe(false);
  });

  it('combine les termes de haut niveau en ET implicite', () => {
    const domain: DomainNode = [['a', '=', 1], ['b', '=', 2]];
    expect(evaluateDomain({ a: 1, b: 2 }, domain)).toBe(true);
    expect(evaluateDomain({ a: 1, b: 3 }, domain)).toBe(false);
  });

  it('applique le connecteur "|" (OU)', () => {
    const domain: DomainNode = ['|', ['ville', '=', 'Paris'], ['ville', '=', 'Lyon']];
    expect(evaluateDomain({ ville: 'Paris' }, domain)).toBe(true);
    expect(evaluateDomain({ ville: 'Lyon' }, domain)).toBe(true);
    expect(evaluateDomain({ ville: 'Nice' }, domain)).toBe(false);
  });

  it('applique le connecteur "&" explicite imbriqué dans un "|"', () => {
    // (a=1 ET b=2) OU c=3
    const domain: DomainNode = ['|', '&', ['a', '=', 1], ['b', '=', 2], ['c', '=', 3]];
    expect(evaluateDomain({ a: 1, b: 2, c: 0 }, domain)).toBe(true);
    expect(evaluateDomain({ a: 1, b: 0, c: 3 }, domain)).toBe(true);
    expect(evaluateDomain({ a: 1, b: 0, c: 0 }, domain)).toBe(false);
  });

  it('applique le connecteur "!" (NON)', () => {
    const domain: DomainNode = ['!', ['status', '=', 'archive']];
    expect(evaluateDomain({ status: 'actif' }, domain)).toBe(true);
    expect(evaluateDomain({ status: 'archive' }, domain)).toBe(false);
  });

  it('opérateurs de comparaison numérique', () => {
    expect(evaluateDomain({ n: 5 }, [['n', '>', 3]])).toBe(true);
    expect(evaluateDomain({ n: 5 }, [['n', '<', 3]])).toBe(false);
    expect(evaluateDomain({ n: 5 }, [['n', '>=', 5]])).toBe(true);
    expect(evaluateDomain({ n: 5 }, [['n', '<=', 4]])).toBe(false);
  });

  it('opérateurs in / not in', () => {
    expect(evaluateDomain({ grade: 6 }, [['grade', 'in', [6, 5]]])).toBe(true);
    expect(evaluateDomain({ grade: 4 }, [['grade', 'in', [6, 5]]])).toBe(false);
    expect(evaluateDomain({ grade: 4 }, [['grade', 'not in', [6, 5]]])).toBe(true);
  });

  it('like/ilike sont toujours des sous-chaînes (même convention que access_control.py)', () => {
    expect(evaluateDomain({ name: 'Sixième A' }, [['name', 'like', 'ième']])).toBe(true);
    expect(evaluateDomain({ name: 'Sixième A' }, [['name', 'ilike', 'SIXIÈME']])).toBe(true);
    expect(evaluateDomain({ name: 'Sixième A' }, [['name', 'like', 'SIXIÈME']])).toBe(false);
  });

  it('ne lève jamais sur un domaine structurellement invalide — repli sur true', () => {
    const consoleWarn = console.warn;
    console.warn = () => {};
    expect(evaluateDomain({ a: 1 }, ['&', ['a', '=', 1]] as DomainNode)).toBe(true); // '&' incomplet
    console.warn = consoleWarn;
  });
});

describe('domainTreeToPrefix / prefixToDomainTree — round-trip', () => {
  it('un groupe vide donne un domaine vide', () => {
    expect(domainTreeToPrefix({ connector: '&', children: [] })).toEqual([]);
  });

  it('une seule condition ne produit aucun connecteur superflu', () => {
    const tree: DomainGroupNode = { connector: '&', children: [{ field: 'a', operator: '=', value: 1 }] };
    expect(domainTreeToPrefix(tree)).toEqual([['a', '=', 1]]);
  });

  it('un groupe OU à 2 conditions', () => {
    const tree: DomainGroupNode = {
      connector: '|',
      children: [{ field: 'ville', operator: '=', value: 'Paris' }, { field: 'ville', operator: '=', value: 'Lyon' }],
    };
    const prefix = domainTreeToPrefix(tree);
    expect(prefix).toEqual(['|', ['ville', '=', 'Paris'], ['ville', '=', 'Lyon']]);
    // Round-trip : reparser doit redonner un arbre équivalent (même connecteur, mêmes enfants).
    expect(prefixToDomainTree(prefix)).toEqual(tree);
  });

  it('un groupe ET à 3 conditions s\'aplatit en un seul groupe (pas de sous-groupes inutiles)', () => {
    const tree: DomainGroupNode = {
      connector: '&',
      children: [
        { field: 'a', operator: '=', value: 1 },
        { field: 'b', operator: '=', value: 2 },
        { field: 'c', operator: '=', value: 3 },
      ],
    };
    const prefix = domainTreeToPrefix(tree);
    expect(prefix).toEqual(['&', '&', ['a', '=', 1], ['b', '=', 2], ['c', '=', 3]]);
    const reparsed = prefixToDomainTree(prefix);
    expect(reparsed.connector).toBe('&');
    expect(reparsed.children).toHaveLength(3);
  });

  it('un sous-groupe imbriqué de connecteur différent reste imbriqué', () => {
    const tree: DomainGroupNode = {
      connector: '&',
      children: [
        { field: 'active', operator: '=', value: true },
        { connector: '|', children: [{ field: 'a', operator: '=', value: 1 }, { field: 'b', operator: '=', value: 2 }] },
      ],
    };
    const prefix = domainTreeToPrefix(tree);
    // Round-trip fonctionnellement équivalent : évalué comme active=true ET (a=1 OU b=2).
    expect(evaluateDomain({ active: true, a: 1, b: 0 }, prefix)).toBe(true);
    expect(evaluateDomain({ active: true, a: 0, b: 0 }, prefix)).toBe(false);
    expect(evaluateDomain({ active: false, a: 1, b: 0 }, prefix)).toBe(false);
  });

  it('prefixToDomainTree sur un domaine vide/absent renvoie un groupe ET vide', () => {
    expect(prefixToDomainTree([])).toEqual({ connector: '&', children: [] });
    expect(prefixToDomainTree(undefined)).toEqual({ connector: '&', children: [] });
  });

  it('rejette explicitement "!" (non représentable dans l\'arbre ET/OU de l\'éditeur visuel)', () => {
    expect(() => prefixToDomainTree(['!', ['a', '=', 1]])).toThrow();
  });
});

describe('evaluateDomain : champs multiples et valeur vide (notation Odoo)', () => {
  const course = { id: 1, division_ids: [12, 14], timeslot_id: null, status: 'UNPLACED' };
  it('« = » et « in » sur un champ multiple testent l\'appartenance', () => {
    expect(evaluateDomain(course, [['division_ids', '=', 12]])).toBe(true);
    expect(evaluateDomain(course, [['division_ids', 'in', [13, 14]]])).toBe(true);
    expect(evaluateDomain(course, [['division_ids', 'in', [13]]])).toBe(false);
    expect(evaluateDomain(course, [['division_ids', 'not in', [13]]])).toBe(true);
    expect(evaluateDomain(course, [['division_ids', '!=', 12]])).toBe(false);
  });
  it('« false » désigne une valeur vide', () => {
    expect(evaluateDomain(course, [['timeslot_id', '=', false]])).toBe(true);
    expect(evaluateDomain(course, [['timeslot_id', '!=', false]])).toBe(false);
    expect(evaluateDomain({ division_ids: [] }, [['division_ids', '=', false]])).toBe(true);
  });
});

// Entonnoir d'un en-tête de colonne (architecture.md § 15.AO) : la condition ajoutée vient en ET à
// la fin de ce qui est déjà filtré, quelle que soit la forme de l'arbre.
describe('appendConditionWithAnd', () => {
  const cond = { field: 'name', operator: 'ilike' as const, value: '' };

  it('ajoute la condition à la fin d\'une racine en ET', () => {
    const tree: DomainGroupNode = { connector: '&', children: [{ field: 'a', operator: '=', value: 1 }] };
    const result = appendConditionWithAnd(tree, cond);
    expect(result).toEqual({ connector: '&', children: [{ field: 'a', operator: '=', value: 1 }, cond] });
    expect(tree.children).toHaveLength(1); // l'arbre reçu n'est pas modifié
  });

  it('part d\'un arbre vide', () => {
    expect(appendConditionWithAnd({ connector: '&', children: [] }, cond)).toEqual({ connector: '&', children: [cond] });
  });

  it('fait d\'une racine en OU le premier terme d\'un nouveau ET', () => {
    const or: DomainGroupNode = { connector: '|', children: [{ field: 'a', operator: '=', value: 1 }, { field: 'b', operator: '=', value: 2 }] };
    const result = appendConditionWithAnd(or, cond);
    expect(result).toEqual({ connector: '&', children: [or, cond] });
    expect(domainTreeToPrefix(result)).toEqual(['&', '|', ['a', '=', 1], ['b', '=', 2], ['name', 'ilike', '']]);
  });

  it('traite une racine en OU d\'un seul terme comme un ET', () => {
    const single: DomainGroupNode = { connector: '|', children: [{ field: 'a', operator: '=', value: 1 }] };
    expect(appendConditionWithAnd(single, cond)).toEqual({ connector: '&', children: [{ field: 'a', operator: '=', value: 1 }, cond] });
  });
});

// Liste multiple (architecture.md § 15.AO) : la ligne ne porte que des numéros ; nom d'usage et
// enregistrement complet viennent du contexte (options du champ).
describe('liste multiple', () => {
  // Le nom d'un enregistrement lié vient de la ligne (`relation_names`) ; le sous-filtre `any` n'est
  // évalué que par le serveur (audit SEP-5 temps 2).
  const ctx: DomainContext = {};
  const NAMES: Record<number, string> = { 1: 'Ada Lovelace', 2: 'Alan Turing' };
  const course = (ids: number[]) => ({ teacher_ids: ids, relation_names: { teacher_ids: ids.map(id => [id, NAMES[id]]) } });

  it('contient l\'un de, ne contient aucun de', () => {
    expect(evaluateDomain(course([1, 2]), [['teacher_ids', 'in', [2, 3]]], ctx)).toBe(true);
    expect(evaluateDomain(course([1]), [['teacher_ids', 'in', [2, 3]]], ctx)).toBe(false);
    expect(evaluateDomain(course([1]), [['teacher_ids', 'not in', [2]]], ctx)).toBe(true);
    expect(evaluateDomain(course([1, 2]), [['teacher_ids', 'not in', [2]]], ctx)).toBe(false);
  });

  it('est vide, n\'est pas vide', () => {
    expect(evaluateDomain(course([]), [['teacher_ids', '=', false]], ctx)).toBe(true);
    expect(evaluateDomain(course([1]), [['teacher_ids', '=', false]], ctx)).toBe(false);
    expect(evaluateDomain(course([1]), [['teacher_ids', '!=', false]], ctx)).toBe(true);
  });

  it('contient le texte : nom d\'usage d\'un enregistrement lié (porté par la ligne), casse ignorée', () => {
    expect(evaluateDomain(course([1, 2]), [['teacher_ids', 'ilike', 'turing']], ctx)).toBe(true);
    expect(evaluateDomain(course([1]), [['teacher_ids', 'ilike', 'turing']], ctx)).toBe(false);
    // Ligne sans noms : rien ne correspond.
    expect(evaluateDomain({ teacher_ids: [2] }, [['teacher_ids', 'ilike', 'turing']])).toBe(false);
  });

  it('correspond à : jamais évalué dans le navigateur (le serveur le fait)', () => {
    expect(evaluateDomain(course([1, 2]), [['teacher_ids', 'any', [['first_name', '=', 'Alan']]]], ctx)).toBe(false);
  });

  it('convertit le sous-filtre d\'un « correspond à » entre arbre et notation préfixée', () => {
    const domain: DomainNode = ['&', ['name', 'ilike', 'x'], ['teacher_ids', 'any', ['|', ['first_name', '=', 'Ada'], ['first_name', '=', 'Alan']]]];
    const tree = prefixToDomainTree(domain);
    const anyNode = tree.children[1] as DomainConditionNode;
    expect(anyNode.operator).toBe('any');
    expect(anyNode.value).toEqual({ connector: '|', children: [{ field: 'first_name', operator: '=', value: 'Ada' }, { field: 'first_name', operator: '=', value: 'Alan' }] });
    expect(domainTreeToPrefix(tree)).toEqual(domain);
  });

  it('suit la capacité « filtrable » publiée par le modèle', () => {
    // generic.py::_publish_capabilities : un many2many est filtrable, un one2many ne l'est pas.
    expect(isFieldFilterableInDomain({ type: 'multiselect', filterable: true })).toBe(true);
    expect(isFieldFilterableInDomain({ type: 'multiselect', filterable: false })).toBe(false);
    expect(isFieldFilterableInDomain({ type: 'text' })).toBe(true);
  });
});

describe('date-heure filtrée à la journée', () => {
  // Horodatage du serveur, en UTC sans fuseau (create_date) ; 23h30 UTC le 28 est le 29 à Paris.
  process.env.TZ = 'Europe/Paris';
  const ctx: DomainContext = { isDateTime: (key) => key === 'create_date' };
  const tard = { create_date: '2026-12-28T23:30:00' };

  it('compare le jour local, pas le texte', () => {
    expect(evaluateDomain(tard, [['create_date', '=', '2026-12-29']], ctx)).toBe(true);
    expect(evaluateDomain(tard, [['create_date', '=', '2026-12-28']], ctx)).toBe(false);
    expect(evaluateDomain(tard, [['create_date', '>=', '2026-12-29']], ctx)).toBe(true);
    expect(evaluateDomain(tard, [['create_date', '<', '2026-12-29']], ctx)).toBe(false);
  });

  it('se présente au constructeur de filtre comme une date', () => {
    expect(asFilterField({ key: 'create_date', type: 'text', dateTime: true }).type).toBe('date');
    expect(asFilterField({ key: 'name', type: 'text' }).type).toBe('text');
  });
});
