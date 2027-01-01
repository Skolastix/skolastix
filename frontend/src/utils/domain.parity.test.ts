/**
 * Un seul langage de domaines, deux évaluateurs (audit d'architecture du 2026-12-29, SEP-2 et
 * SEP-5) : les cas de backend/tests/domain_parity_cases.json sont rejoués ici contre l'évaluateur
 * du navigateur, et par backend/tests/test_domain_parity.py contre le compilateur SQL du serveur
 * (`access_control.compile_domain`), avec le même résultat attendu.
 */
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, it, expect } from 'vitest';
import { evaluateDomainStrict, type DomainNode } from './domain';
import { evaluateCondition } from './fieldExpressions';

const CASES: { records: Array<Record<string, unknown>>; cases: Array<{ domain: DomainNode; expected: string[] }> } = JSON.parse(
  readFileSync(resolve(__dirname, '../../../backend/tests/domain_parity_cases.json'), 'utf-8'),
);

const label = (domain: DomainNode) => JSON.stringify(domain);

describe('domaines : mêmes lignes que le serveur', () => {
  for (const { domain, expected } of CASES.cases) {
    it(label(domain), () => {
      const codes = CASES.records.filter((record) => evaluateDomainStrict(record, domain)).map((record) => record.code).sort();
      expect(codes).toEqual([...expected].sort());
    });
  }
});

describe('conditions d\'interface : même langage, même résultat', () => {
  for (const { domain, expected } of CASES.cases) {
    it(label(domain), () => {
      const codes = CASES.records.filter((record) => evaluateCondition(domain, { model: record })).map((record) => record.code).sort();
      expect(codes).toEqual([...expected].sort());
    });
  }
});
