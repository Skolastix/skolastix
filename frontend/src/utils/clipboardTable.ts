// Tableau <-> texte séparé par des tabulations, tel que le presse-papiers des tableurs le produit
// et le lit (Excel, LibreOffice) — voir architecture.md § 29. Même règles que le format TSV du
// serveur (core/data_exchange/formats/tsv_format.py) : une cellule qui contient une tabulation, un
// retour à la ligne ou un guillemet est entourée de guillemets, guillemets internes doublés ; une
// cellule qui ressemble à une formule (=, +, -, @) est précédée d'une apostrophe, que les tableurs
// n'affichent pas, pour qu'ils ne l'exécutent jamais.

const FORMULA_PREFIXES = ['=', '+', '-', '@'];

function cellToText(value: unknown): string {
  if (value === null || value === undefined) return '';
  let text = String(value);
  if (FORMULA_PREFIXES.some((prefix) => text.startsWith(prefix))) text = `'${text}`;
  if (/[\t\n\r"]/.test(text)) text = `"${text.replace(/"/g, '""')}"`;
  return text;
}

export function tableToTsv(header: string[], rows: unknown[][]): string {
  return [header, ...rows].map((row) => row.map(cellToText).join('\t')).join('\r\n');
}

// Lecture d'un collage : lignes de cellules, guillemets respectés (une cellule entre guillemets peut
// contenir tabulations et retours à la ligne), apostrophe d'une formule neutralisée retirée, lignes
// vides finales ignorées.
export function tsvToTable(text: string): string[][] {
  const rows: string[][] = [];
  let row: string[] = [];
  let cell = '';
  let quoted = false;
  let index = 0;
  while (index < text.length) {
    const char = text[index];
    if (quoted) {
      if (char === '"' && text[index + 1] === '"') { cell += '"'; index += 2; continue; }
      if (char === '"') { quoted = false; index += 1; continue; }
      cell += char; index += 1; continue;
    }
    if (char === '"' && cell === '') { quoted = true; index += 1; continue; }
    if (char === '\t') { row.push(cell); cell = ''; index += 1; continue; }
    if (char === '\r' || char === '\n') {
      row.push(cell); rows.push(row); row = []; cell = '';
      index += char === '\r' && text[index + 1] === '\n' ? 2 : 1;
      continue;
    }
    cell += char; index += 1;
  }
  if (cell !== '' || row.length) { row.push(cell); rows.push(row); }
  const unneutralize = (value: string) =>
    value.length > 1 && value[0] === "'" && FORMULA_PREFIXES.includes(value[1]) ? value.slice(1) : value;
  const cleaned = rows.map((r) => r.map(unneutralize));
  while (cleaned.length && cleaned[cleaned.length - 1].every((value) => value.trim() === '')) cleaned.pop();
  return cleaned;
}
