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

const serverDir = '.next/standalone/.next/server';
let goBinBytes = 0;
let goBinName = '';
for (const f of fs.readdirSync(serverDir)) {
  if (f.startsWith('go-routes-')) {
    goBinName = f;
    goBinBytes += fs.statSync(path.join(serverDir, f)).size;
  }
}

const standaloneBytes = dirSize('.next/standalone');
const apiRoutesBytes = goBinBytes + dirSize('.next/standalone/.next/server/app/api');
const nodeModulesBytes = dirSize('.next/standalone/node_modules');

const metrics = {
  runtime: 'go',
  go_binary_name: goBinName,
  go_binary_bytes: goBinBytes,
  api_artifact_bytes: apiRoutesBytes,
  standalone_bundle_bytes: standaloneBytes,
  standalone_node_modules_bytes: nodeModulesBytes,
};
fs.writeFileSync('/app/build-metrics.json', JSON.stringify(metrics, null, 2));
