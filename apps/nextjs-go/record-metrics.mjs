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

// Enable optional Switchyard Go server (__NEXT_EXPERIMENTAL_SWITCHYARD=1) in standalone server.js
const serverJsPath = '.next/standalone/server.js';
let serverJs = fs.readFileSync(serverJsPath, 'utf8');
if (!serverJs.includes('startSwitchyard')) {
  const importTarget = "const { startServer } = require('next/dist/server/lib/start-server')";
  const callTarget = 'startServer({';
  if (!serverJs.includes(importTarget) || !serverJs.includes(callTarget)) {
    throw new Error(`Unexpected standalone server.js format at ${serverJsPath}`);
  }
  serverJs = serverJs
    .replace(
      importTarget,
      `${importTarget}\nconst { startSwitchyard, isSwitchyardEnabled } = require('next/dist/server/lib/switchyard')\nconst launchServer = isSwitchyardEnabled() ? startSwitchyard : startServer`,
    )
    .replace(callTarget, 'launchServer({');
  fs.writeFileSync(serverJsPath, serverJs, 'utf8');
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
const switchyardPath = '.switchyard/switchyard-linux-arm64';
const switchyardBinBytes = fs.existsSync(switchyardPath) ? fs.statSync(switchyardPath).size : 0;

const baseMetrics = {
  runtime: 'go',
  go_binary_name: goBinName,
  go_binary_bytes: goBinBytes,
  api_artifact_bytes: apiRoutesBytes,
  standalone_node_modules_bytes: nodeModulesBytes,
};

fs.writeFileSync(
  '/app/build-metrics-node.json',
  JSON.stringify(
    {
      ...baseMetrics,
      server: 'node',
      switchyard_binary_bytes: 0,
      standalone_bundle_bytes: standaloneBytes,
    },
    null,
    2,
  ),
);

fs.writeFileSync(
  '/app/build-metrics-goserver.json',
  JSON.stringify(
    {
      ...baseMetrics,
      server: 'goserver',
      switchyard_binary_bytes: switchyardBinBytes,
      standalone_bundle_bytes: standaloneBytes + switchyardBinBytes,
    },
    null,
    2,
  ),
);
