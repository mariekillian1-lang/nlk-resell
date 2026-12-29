// Vrai PostgreSQL 17 local (sans Docker), pour développer et tester sans toucher au cloud.
// Usage : npm start            -> port 54329, données conservées dans ./data
import EmbeddedPostgres from 'embedded-postgres';
import { existsSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import path from 'node:path';

const here = path.dirname(fileURLToPath(import.meta.url));
const dir = path.join(here, 'data');
const port = Number(process.env.PG_PORT ?? 54329);
const pg = new EmbeddedPostgres({
  databaseDir: dir, user: 'postgres', password: 'postgres', port, persistent: true,
  initdbFlags: ['--encoding=UTF8', '--locale=C'],
  // N'écoute que sur la machine locale : ce mot de passe est volontairement trivial.
  postgresFlags: ['-c', 'listen_addresses=127.0.0.1'],
});
if (!existsSync(path.join(dir, 'PG_VERSION'))) await pg.initialise();
await pg.start();
for (const db of ['nlk', 'nlk_test']) { try { await pg.createDatabase(db); } catch { /* existe déjà */ } }
console.log(`PostgreSQL prêt sur 127.0.0.1:${port} (bases nlk et nlk_test)`);
const stop = async () => { await pg.stop(); process.exit(0); };
process.on('SIGINT', stop); process.on('SIGTERM', stop);
setInterval(() => {}, 1 << 30);
