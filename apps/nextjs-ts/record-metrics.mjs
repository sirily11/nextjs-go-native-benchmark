import fs from 'node:fs';
import path from 'node:path';

function dirSize(p) {
  if (!fs.existsSync(p)) return 0;
  let total = 0;
  for (const entry of fs.readdirSync(p, { withFileTypes: true })) {
    const full = path.join(p, entry.name);
    if (entry.isDirectory()) total += dirSize(full);
    else if (entry.isFile()) total += fs.statSync(full).size;
  }
  return total;
}

const standaloneBytes = dirSize('.next/standalone');
const apiRoutesBytes =
  dirSize('.next/standalone/.next/server/app/api') +
  dirSize('.next/standalone/.next/server/chunks');
const nodeModulesBytes = dirSize('.next/standalone/node_modules');

const metrics = {
  runtime: 'ts',
  go_binary_bytes: 0,
  api_artifact_bytes: apiRoutesBytes,
  standalone_bundle_bytes: standaloneBytes,
  standalone_node_modules_bytes: nodeModulesBytes,
};
fs.writeFileSync('/app/build-metrics.json', JSON.stringify(metrics, null, 2));
