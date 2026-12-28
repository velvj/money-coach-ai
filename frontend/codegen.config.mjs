// `npm run codegen`: RTK Query endpoints and types from the API schema (ARCHITECTURE 9 `api/generated/`).
// The schema file is written by `uv run task openapi` (from backend/), so no server has to be running.
// refresh and logout act on the refresh cookie, so only src/api/session.ts may call them (under one lock).
const EXCLUDED = ['refresh', 'logout', 'health', 'ready']

/** @type {import('@rtk-query/codegen-openapi').ConfigFile} */
export default {
  schemaFile: './openapi.json',
  apiFile: './src/api/baseApi.ts',
  apiImport: 'baseApi',
  outputFile: './src/api/generated/api.ts',
  exportName: 'api',
  hooks: true,
  filterEndpoints: (name) => !EXCLUDED.includes(name),
}
