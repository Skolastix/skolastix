// Un catalogue de traduction `.po` importé par le code : ses traductions, compilées par le greffon
// Vite `vite-plugin-po.ts` (voir specs/architecture.md § 28.L).
declare module '*.po' {
  const catalog: Record<string, string | string[] | Record<string, string | string[]>>;
  export default catalog;
}
