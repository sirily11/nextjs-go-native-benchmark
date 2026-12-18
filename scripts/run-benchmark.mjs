#!/usr/bin/env node
import { execFileSync, spawn, spawnSync } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const ROOT_DIR = path.resolve(__dirname, '..');

const CLUSTER_NAME = process.env.CLUSTER_NAME || 'nextjs-bench';
const KUBE_CONTEXT = `kiac-${CLUSTER_NAME}`;
const NAMESPACE = process.env.NAMESPACE || 'nextjs-bench';
const POD_CPU_LIMIT = process.env.POD_CPU_LIMIT || '500m';
const POD_MEM_LIMIT = process.env.POD_MEM_LIMIT || '512Mi';
const RUN_LABEL = process.env.RUN_LABEL || `cpu${POD_CPU_LIMIT}-mem${POD_MEM_LIMIT}`;
const BOOT_TRIALS = Number(process.env.BOOT_TRIALS || 3);
const IDLE_DURATION_SEC = Number(process.env.IDLE_DURATION_SEC || 12);
const SWEEP_DURATION_SEC = Number(process.env.SWEEP_DURATION_SEC || 6);
const COMPLEX_SWEEP_DURATION_SEC = Number(process.env.COMPLEX_SWEEP_DURATION_SEC || 8);
const FULL_LOAD_DURATION_SEC = Number(process.env.FULL_LOAD_DURATION_SEC || 15);
const LOADGEN_BIN = path.join(ROOT_DIR, 'scripts', 'loadgen', 'loadgen');

const TIERS = {
  simple: {
    path: '/api/simple?name=benchmark',
    concurrencies: parseCSVNums(process.env.SIMPLE_CONCURRENCIES, [1, 10, 25, 50, 100, 200, 400]),
    durationSec: SWEEP_DURATION_SEC,
    timeoutSec: 5,
    sloP95Ms: 200,
    fullLoadConcurrency: Number(process.env.SIMPLE_FULL_LOAD_C || 100),
  },
  medium: {
    path: '/api/medium',
    concurrencies: parseCSVNums(process.env.MEDIUM_CONCURRENCIES, [1, 5, 15, 30, 60, 100, 200]),
    durationSec: SWEEP_DURATION_SEC,
    timeoutSec: 5,
    sloP95Ms: 500,
    fullLoadConcurrency: Number(process.env.MEDIUM_FULL_LOAD_C || 60),
  },
  complex: {
    path: '/api/complex?width=480&height=360&quality=80&blur=2',
    concurrencies: parseCSVNums(process.env.COMPLEX_CONCURRENCIES, [1, 2, 4, 8, 16, 32]),
    durationSec: COMPLEX_SWEEP_DURATION_SEC,
    timeoutSec: 12,
    sloP95Ms: 2500,
    fullLoadConcurrency: Number(process.env.COMPLEX_FULL_LOAD_C || 16),
  },
};

function parseCSVNums(raw, fallback) {
  if (!raw) return fallback;
  const nums = raw
    .split(',')
    .map((s) => Number(s.trim()))
    .filter((n) => Number.isFinite(n) && n > 0);
  return nums.length > 0 ? nums : fallback;
}

function log(msg) {
  const ts = new Date().toISOString().slice(11, 19);
  console.log(`[${ts}] ${msg}`);
}

function sleep(ms) {
  return new Promise((r) => setTimeout(r, ms));
}

function kubectl(args, opts = {}) {
  return execFileSync('kubectl', ['--context', KUBE_CONTEXT, ...args], {
    encoding: 'utf8',
    stdio: opts.stdio || ['ignore', 'pipe', 'pipe'],
    input: opts.input,
  });
}

function kubectlApplyYaml(yamlText) {
  const res = spawnSync('kubectl', ['--context', KUBE_CONTEXT, 'apply', '-f', '-'], {
    input: yamlText,
    encoding: 'utf8',
  });
  if (res.status !== 0) {
    throw new Error(`kubectl apply failed: ${res.stderr || res.stdout}`);
  }
}

function getPodName(appLabel) {
  const out = kubectl([
    '-n',
    NAMESPACE,
    'get',
    'pods',
    '-l',
    `app=${appLabel}`,
    '--field-selector=status.phase=Running',
    '-o',
    'jsonpath={.items[0].metadata.name}',
  ]).trim();
  if (!out) throw new Error(`No running pod found for app=${appLabel}`);
  return out;
}

function getPodRestarts(appLabel) {
  try {
    const out = kubectl([
      '-n',
      NAMESPACE,
      'get',
      'pods',
      '-l',
      `app=${appLabel}`,
      '-o',
      'jsonpath={.items[0].status.containerStatuses[0].restartCount}',
    ]).trim();
    return Number(out || 0);
  } catch {
    return 0;
  }
}

async function waitForDeploymentAndLB(appLabel) {
  log(`Waiting for deployment ${appLabel} rollout...`);
  kubectl(['-n', NAMESPACE, 'rollout', 'status', `deployment/${appLabel}`, '--timeout=180s']);

  let ip = '';
  for (let i = 0; i < 60; i++) {
    ip = kubectl([
      '-n',
      NAMESPACE,
      'get',
      'svc',
      appLabel,
      '-o',
      'jsonpath={.status.loadBalancer.ingress[0].ip}',
    ]).trim();
    if (ip) break;
    await sleep(1000);
  }
  if (!ip) throw new Error(`Timed out waiting for LoadBalancer IP on svc/${appLabel}`);

  const svcPort = kubectl([
    '-n',
    NAMESPACE,
    'get',
    'svc',
    appLabel,
    '-o',
    'jsonpath={.spec.ports[0].port}',
  ]).trim() || '3000';

  const baseUrl = `http://${ip}:${svcPort}`;
  for (let i = 0; i < 60; i++) {
    try {
      const r = await fetch(`${baseUrl}/api/health`, { signal: AbortSignal.timeout(2000) });
      if (r.ok) {
        log(`${appLabel} reachable at ${baseUrl}`);
        return baseUrl;
      }
    } catch {
      // retry
    }
    await sleep(500);
  }
  throw new Error(`${appLabel} at ${baseUrl} did not become healthy`);
}

function deployApps() {
  log(`Deploying nextjs-ts and nextjs-go to kiac cluster '${CLUSTER_NAME}' (CPU=${POD_CPU_LIMIT}, RAM=${POD_MEM_LIMIT})...`);
  const nsYaml = fs.readFileSync(path.join(ROOT_DIR, 'k8s', 'namespace.yaml'), 'utf8');
  kubectlApplyYaml(nsYaml);

  for (const name of ['nextjs-ts', 'nextjs-go']) {
    let yaml = fs.readFileSync(path.join(ROOT_DIR, 'k8s', `${name}.yaml`), 'utf8');
    yaml = yaml
      .replaceAll('__POD_CPU_LIMIT__', POD_CPU_LIMIT)
      .replaceAll('__POD_MEM_LIMIT__', POD_MEM_LIMIT);
    kubectlApplyYaml(yaml);
  }
}

function getContainerImageSizes() {
  const raw = execFileSync('container', ['image', 'list', '--format', 'json'], {
    encoding: 'utf8',
  });
  const list = JSON.parse(raw);
  const sizes = {};
  for (const item of list) {
    const name = item?.configuration?.name || '';
    const variants = Array.isArray(item?.variants) ? item.variants : [];
    const arm64 = variants.find((v) => v?.platform?.architecture === 'arm64') || variants[0];
    const sizeBytes = arm64?.size || 0;
    if (name.includes('localhost/nextjs-ts:bench')) sizes.ts = { image_name: name, oci_image_bytes: sizeBytes };
    if (name.includes('localhost/nextjs-go:bench')) sizes.go = { image_name: name, oci_image_bytes: sizeBytes };
  }
  return sizes;
}

function getPodBuildAndDiskMetrics(appLabel) {
  const pod = getPodName(appLabel);
  const metricsJson = kubectl(['-n', NAMESPACE, 'exec', pod, '--', 'cat', '/app/build-metrics.json']);
  const buildMetrics = JSON.parse(metricsJson);
  const duOut = kubectl(['-n', NAMESPACE, 'exec', pod, '--', 'du', '-sk', '/app']).trim();
  const appDiskKB = Number(duOut.split(/\s+/)[0] || 0);
  return {
    ...buildMetrics,
    app_unpacked_bytes: appDiskKB * 1024,
  };
}

/**
 * Measure cold-start time inside the constrained pod container (exact ms precision)
 * by launching a fresh `node server.js` on port 3999 and polling until first 200 OK
 * on /api/health and /api/simple.
 */
function measureAppColdStart(appLabel, trials) {
  const pod = getPodName(appLabel);
  const script = `
const { spawn } = require('node:child_process');
async function trial(port) {
  const t0 = performance.now();
  const p = spawn('node', ['server.js'], {
    cwd: '/app',
    env: { ...process.env, PORT: String(port), HOSTNAME: '127.0.0.1' },
    stdio: 'ignore',
  });
  let healthMs = null;
  let simpleMs = null;
  const deadline = t0 + 15000;
  try {
    while (performance.now() < deadline) {
      try {
        const r = await fetch('http://127.0.0.1:' + port + '/api/health');
        if (r.ok) {
          healthMs = performance.now() - t0;
          break;
        }
      } catch {}
      await new Promise(r => setTimeout(r, 10));
    }
    const r2 = await fetch('http://127.0.0.1:' + port + '/api/simple?name=boot');
    if (r2.ok) {
      await r2.text();
      simpleMs = performance.now() - t0;
    }
  } finally {
    p.kill('SIGTERM');
    await new Promise(r => setTimeout(r, 250));
  }
  return { health_ms: Number((healthMs || 0).toFixed(2)), first_api_ms: Number((simpleMs || 0).toFixed(2)) };
}
(async () => {
  const out = [];
  for (let i = 0; i < ${trials}; i++) {
    out.push(await trial(3990 + i));
    await new Promise(r => setTimeout(r, 400));
  }
  console.log(JSON.stringify(out));
})();
`;
  const raw = kubectl(['-n', NAMESPACE, 'exec', pod, '--', 'node', '-e', script]);
  return JSON.parse(raw.trim());
}

/**
 * Measure full Kubernetes Pod cold-start time: delete pod -> wait for new pod -> first HTTP 200 OK on LB.
 */
async function measureK8sPodColdStart(appLabel, baseUrl, trials) {
  const results = [];
  for (let i = 0; i < trials; i++) {
    const oldPod = getPodName(appLabel);
    const t0 = performance.now();
    kubectl(['-n', NAMESPACE, 'delete', 'pod', oldPod, '--wait=false']);

    // Wait for old pod to terminate and a new pod to exist
    let newPod = '';
    for (let w = 0; w < 200; w++) {
      const names = kubectl([
        '-n',
        NAMESPACE,
        'get',
        'pods',
        '-l',
        `app=${appLabel}`,
        '-o',
        'jsonpath={.items[*].metadata.name}',
      ])
        .trim()
        .split(/\s+/)
        .filter(Boolean);
      const candidate = names.find((n) => n !== oldPod);
      if (candidate) {
        newPod = candidate;
        break;
      }
      await sleep(50);
    }

    // Wait for new pod to become Ready
    if (newPod) {
      kubectl(['-n', NAMESPACE, 'wait', `pod/${newPod}`, '--for=condition=Ready', '--timeout=120s']);
    }
    const readyMs = performance.now() - t0;

    // Verify first HTTP 200 through LoadBalancer
    let lbMs = readyMs;
    for (let w = 0; w < 100; w++) {
      try {
        const r = await fetch(`${baseUrl}/api/simple?name=coldstart`, {
          signal: AbortSignal.timeout(2000),
        });
        if (r.ok) {
          await r.text();
          lbMs = performance.now() - t0;
          break;
        }
      } catch {
        // retry
      }
      await sleep(50);
    }
    results.push({
      trial: i + 1,
      pod_ready_ms: Number(readyMs.toFixed(2)),
      lb_first_response_ms: Number(lbMs.toFixed(2)),
    });
    await sleep(1000);
  }
  return results;
}

/**
 * Start a lightweight cgroup v2 sampler inside the pod that prints 1 JSON line per second.
 * Returns a controller object with `.stop()` that resolves to parsed samples & summary.
 */
function startCgroupSampler(appLabel) {
  const pod = getPodName(appLabel);
  const samplerScript = `
const fs = require('node:fs');
function readStats() {
  const cpuRaw = fs.readFileSync('/sys/fs/cgroup/cpu.stat', 'utf8');
  const cpu = {};
  for (const line of cpuRaw.trim().split('\\n')) {
    const [k, v] = line.split(/\\s+/);
    cpu[k] = Number(v);
  }
  const memCur = Number(fs.readFileSync('/sys/fs/cgroup/memory.current', 'utf8').trim());
  let memPeak = memCur;
  try { memPeak = Number(fs.readFileSync('/sys/fs/cgroup/memory.peak', 'utf8').trim()); } catch {}
  let anonBytes = 0;
  try {
    const ms = fs.readFileSync('/sys/fs/cgroup/memory.stat', 'utf8');
    const m = ms.match(/^anon\\s+(\\d+)/m);
    if (m) anonBytes = Number(m[1]);
  } catch {}
  return {
    ts: Date.now(),
    usage_usec: cpu.usage_usec || 0,
    nr_throttled: cpu.nr_throttled || 0,
    throttled_usec: cpu.throttled_usec || 0,
    mem_bytes: memCur,
    mem_peak_bytes: memPeak,
    anon_bytes: anonBytes,
  };
}
let prev = readStats();
setInterval(() => {
  try {
    const cur = readStats();
    const dtUs = Math.max(1, (cur.ts - prev.ts) * 1000);
    const dUsage = Math.max(0, cur.usage_usec - prev.usage_usec);
    const dThrottled = Math.max(0, cur.throttled_usec - prev.throttled_usec);
    const cpuMillicores = (dUsage / dtUs) * 1000;
    const throttledPct = Math.min(100, (dThrottled / dtUs) * 100);
    console.log(JSON.stringify({
      ts: cur.ts,
      cpu_millicores: Number(cpuMillicores.toFixed(2)),
      throttled_pct: Number(throttledPct.toFixed(2)),
      ram_mib: Number((cur.mem_bytes / (1024 * 1024)).toFixed(2)),
      ram_anon_mib: Number((cur.anon_bytes / (1024 * 1024)).toFixed(2)),
      ram_peak_mib: Number((cur.mem_peak_bytes / (1024 * 1024)).toFixed(2)),
    }));
    prev = cur;
  } catch {}
}, 1000);
`;

  const proc = spawn('kubectl', [
    '--context',
    KUBE_CONTEXT,
    '-n',
    NAMESPACE,
    'exec',
    pod,
    '--',
    'node',
    '-e',
    samplerScript,
  ]);

  const samples = [];
  let buf = '';
  proc.stdout.on('data', (chunk) => {
    buf += chunk.toString('utf8');
    let idx;
    while ((idx = buf.indexOf('\n')) !== -1) {
      const line = buf.slice(0, idx).trim();
      buf = buf.slice(idx + 1);
      if (line.startsWith('{')) {
        try {
          samples.push(JSON.parse(line));
        } catch {
          // ignore partial line
        }
      }
    }
  });

  return {
    async stop() {
      proc.kill('SIGTERM');
      await new Promise((resolve) => {
        const t = setTimeout(() => {
          try {
            proc.kill('SIGKILL');
          } catch {}
          resolve();
        }, 1500);
        proc.once('exit', () => {
          clearTimeout(t);
          resolve();
        });
      });
      return summarizeResourceSamples(samples);
    },
  };
}

function summarizeResourceSamples(samples) {
  if (samples.length === 0) {
    return {
      sample_count: 0,
      cpu_millicores: { avg: 0, min: 0, max: 0, p95: 0 },
      throttled_pct: { avg: 0, max: 0 },
      ram_mib: { avg: 0, min: 0, max: 0 },
      ram_anon_mib: { avg: 0, max: 0 },
      samples: [],
    };
  }
  const cpus = samples.map((s) => s.cpu_millicores).sort((a, b) => a - b);
  const rams = samples.map((s) => s.ram_mib).sort((a, b) => a - b);
  const anons = samples.map((s) => s.ram_anon_mib).sort((a, b) => a - b);
  const thr = samples.map((s) => s.throttled_pct);
  const avg = (arr) => Number((arr.reduce((a, b) => a + b, 0) / arr.length).toFixed(2));
  const p95 = (sorted) => sorted[Math.min(sorted.length - 1, Math.ceil(sorted.length * 0.95) - 1)];

  return {
    sample_count: samples.length,
    cpu_millicores: {
      avg: avg(cpus),
      min: cpus[0],
      max: cpus[cpus.length - 1],
      p95: p95(cpus),
    },
    throttled_pct: {
      avg: avg(thr),
      max: Math.max(...thr),
    },
    ram_mib: {
      avg: avg(rams),
      min: rams[0],
      max: rams[rams.length - 1],
    },
    ram_anon_mib: {
      avg: avg(anons),
      max: anons[anons.length - 1],
    },
    samples,
  };
}

function getKubectlTopSnapshot() {
  try {
    const out = kubectl(['-n', NAMESPACE, 'top', 'pods', '--no-headers']).trim();
    const res = {};
    for (const line of out.split('\n')) {
      const parts = line.trim().split(/\s+/);
      if (parts.length >= 3) {
        const [pod, cpu, mem] = parts;
        if (pod.startsWith('nextjs-ts')) res.ts = { pod, cpu, memory: mem };
        if (pod.startsWith('nextjs-go')) res.go = { pod, cpu, memory: mem };
      }
    }
    return res;
  } catch {
    return null;
  }
}

async function runLoadgen({ url, mode, concurrency, durationSec, warmupSec = 1, timeoutSec = 10 }) {
  return new Promise((resolve, reject) => {
    const args = [
      '-url',
      url,
      '-mode',
      mode,
      '-concurrency',
      String(concurrency),
      '-duration',
      `${durationSec}s`,
      '-warmup',
      `${warmupSec}s`,
      '-timeout',
      `${timeoutSec}s`,
    ];
    const proc = spawn(LOADGEN_BIN, args, { stdio: ['ignore', 'pipe', 'pipe'] });
    let stdout = '';
    let stderr = '';
    proc.stdout.on('data', (d) => (stdout += d.toString('utf8')));
    proc.stderr.on('data', (d) => (stderr += d.toString('utf8')));
    proc.on('exit', (code) => {
      if (code !== 0) {
        reject(new Error(`loadgen exited ${code}: ${stderr}`));
        return;
      }
      try {
        resolve(JSON.parse(stdout));
      } catch (e) {
        reject(new Error(`Failed to parse loadgen output: ${e.message}\n${stdout}`));
      }
    });
  });
}

async function verifyEndpoints(urls) {
  log('Verifying API functional parity between Go and TS pods...');
  const mediumPayload = {
    seed: 99,
    items: [
      { id: 'item-1', category: 'electronics', price: 149.5, quantity: 2, rating: 4.7 },
      { id: 'item-2', category: 'books', price: 19.99, quantity: 5, rating: 4.3 },
      { id: 'item-3', category: 'electronics', price: 59.0, quantity: 3, rating: 4.1 },
    ],
  };

  const checksums = {};
  for (const rt of ['ts', 'go']) {
    const simpleRes = await (await fetch(`${urls[rt]}/api/simple?name=verify`)).json();
    if (simpleRes.runtime !== rt || simpleRes.status !== 'ok') {
      throw new Error(`Simple API verification failed for ${rt}: ${JSON.stringify(simpleRes)}`);
    }

    const medRes = await (
      await fetch(`${urls[rt]}/api/medium`, {
        method: 'POST',
        headers: { 'content-type': 'application/json' },
        body: JSON.stringify(mediumPayload),
      })
    ).json();
    if (medRes.runtime !== rt || medRes.itemCount !== 3) {
      throw new Error(`Medium API verification failed for ${rt}: ${JSON.stringify(medRes)}`);
    }
    checksums[rt] = medRes.checksum;
  }

  if (checksums.ts !== checksums.go) {
    throw new Error(`Medium API checksum mismatch: ts=${checksums.ts} go=${checksums.go}`);
  }
  log(`Parity verified! Medium SHA-256 checksum matches identically: ${checksums.go.slice(0, 16)}...`);
}

function avgField(arr, key) {
  if (!arr.length) return 0;
  return Number((arr.reduce((s, x) => s + x[key], 0) / arr.length).toFixed(2));
}

async function main() {
  if (!fs.existsSync(LOADGEN_BIN)) {
    throw new Error(`Load generator binary not found at ${LOADGEN_BIN}. Run build first.`);
  }

  // Create timestamped run folder
  const now = new Date();
  const pad = (n) => String(n).padStart(2, '0');
  const stamp = `${now.getFullYear()}${pad(now.getMonth() + 1)}${pad(now.getDate())}-${pad(now.getHours())}${pad(now.getMinutes())}${pad(now.getSeconds())}`;
  const runId = `${stamp}_${RUN_LABEL}`;
  const runDir = path.join(ROOT_DIR, 'benchmark', 'runs', runId);
  fs.mkdirSync(path.join(runDir, 'charts'), { recursive: true });
  log(`Starting benchmark run: ${runId}`);
  log(`Output directory: ${runDir}`);

  // 1. Deploy apps with strict K8s resource limits
  deployApps();
  const urls = {
    ts: await waitForDeploymentAndLB('nextjs-ts'),
    go: await waitForDeploymentAndLB('nextjs-go'),
  };
  await verifyEndpoints(urls);

  // 2. Collect metadata
  const goVer = execFileSync('go', ['version'], { encoding: 'utf8' }).trim();
  const nodeVer = execFileSync('node', ['-v'], { encoding: 'utf8' }).trim();
  const kiacVer = execFileSync('kiac', ['version'], { encoding: 'utf8' }).trim().split('\n')[0];
  const nextPkg = JSON.parse(
    fs.readFileSync(path.join(ROOT_DIR, 'apps', 'nextjs-go', 'package.json'), 'utf8'),
  );

  const metadata = {
    run_id: runId,
    label: RUN_LABEL,
    timestamp_iso: now.toISOString(),
    cluster_name: CLUSTER_NAME,
    kube_context: KUBE_CONTEXT,
    namespace: NAMESPACE,
    pod_limits: {
      cpu: POD_CPU_LIMIT,
      memory: POD_MEM_LIMIT,
      qos_class: 'Guaranteed',
    },
    host: {
      platform: os.platform(),
      arch: os.arch(),
      cpus: os.cpus().length,
      total_ram_gb: Number((os.totalmem() / 1024 ** 3).toFixed(1)),
    },
    versions: {
      next: nextPkg.dependencies.next,
      node: nodeVer,
      go: goVer,
      kiac: kiacVer,
    },
    config: {
      boot_trials: BOOT_TRIALS,
      idle_duration_sec: IDLE_DURATION_SEC,
      sweep_duration_sec: SWEEP_DURATION_SEC,
      complex_sweep_duration_sec: COMPLEX_SWEEP_DURATION_SEC,
      full_load_duration_sec: FULL_LOAD_DURATION_SEC,
      tiers: TIERS,
    },
    endpoints: urls,
  };
  fs.writeFileSync(path.join(runDir, 'metadata.json'), JSON.stringify(metadata, null, 2));

  // 3. Collect Binary Sizes, Image Sizes, and Boot Times
  log('Collecting binary sizes and container image sizes...');
  const imageSizes = getContainerImageSizes();
  const buildDisk = {
    ts: getPodBuildAndDiskMetrics('nextjs-ts'),
    go: getPodBuildAndDiskMetrics('nextjs-go'),
  };

  log(`Measuring cold boot times (${BOOT_TRIALS} trials each)...`);
  const appBoot = {
    ts: measureAppColdStart('nextjs-ts', BOOT_TRIALS),
    go: measureAppColdStart('nextjs-go', BOOT_TRIALS),
  };
  const podBoot = {
    ts: await measureK8sPodColdStart('nextjs-ts', urls.ts, BOOT_TRIALS),
    go: await measureK8sPodColdStart('nextjs-go', urls.go, BOOT_TRIALS),
  };

  const sizesAndBoot = {
    ts: {
      ...buildDisk.ts,
      ...imageSizes.ts,
      app_cold_start_trials: appBoot.ts,
      app_cold_start_health_avg_ms: avgField(appBoot.ts, 'health_ms'),
      app_cold_start_first_api_avg_ms: avgField(appBoot.ts, 'first_api_ms'),
      k8s_pod_boot_trials: podBoot.ts,
      k8s_pod_ready_avg_ms: avgField(podBoot.ts, 'pod_ready_ms'),
      k8s_lb_first_response_avg_ms: avgField(podBoot.ts, 'lb_first_response_ms'),
    },
    go: {
      ...buildDisk.go,
      ...imageSizes.go,
      app_cold_start_trials: appBoot.go,
      app_cold_start_health_avg_ms: avgField(appBoot.go, 'health_ms'),
      app_cold_start_first_api_avg_ms: avgField(appBoot.go, 'first_api_ms'),
      k8s_pod_boot_trials: podBoot.go,
      k8s_pod_ready_avg_ms: avgField(podBoot.go, 'pod_ready_ms'),
      k8s_lb_first_response_avg_ms: avgField(podBoot.go, 'lb_first_response_ms'),
    },
  };
  fs.writeFileSync(path.join(runDir, 'sizes_and_boot.json'), JSON.stringify(sizesAndBoot, null, 2));
  log(
    `Sizes & Boot -> TS img=${(sizesAndBoot.ts.oci_image_bytes / 1e6).toFixed(1)}MB, boot=${sizesAndBoot.ts.app_cold_start_first_api_avg_ms}ms | Go img=${(sizesAndBoot.go.oci_image_bytes / 1e6).toFixed(1)}MB, goBin=${(sizesAndBoot.go.go_binary_bytes / 1e6).toFixed(2)}MB, boot=${sizesAndBoot.go.app_cold_start_first_api_avg_ms}ms`,
  );

  // 4. Measure Idle CPU & RAM (after fresh pods settle)
  log(`Settling pods for 6s before measuring idle CPU & RAM (${IDLE_DURATION_SEC}s)...`);
  // Hit one warmup request per runtime so runtime/Go sidecar is initialized in realistic idle state
  await fetch(`${urls.ts}/api/simple?name=idle-init`);
  await fetch(`${urls.go}/api/simple?name=idle-init`);
  await sleep(6000);

  log('Sampling idle CPU & RAM via container cgroups...');
  const tsIdleSampler = startCgroupSampler('nextjs-ts');
  const goIdleSampler = startCgroupSampler('nextjs-go');
  await sleep((IDLE_DURATION_SEC + 1) * 1000);
  const idleMetrics = {
    duration_sec: IDLE_DURATION_SEC,
    ts: await tsIdleSampler.stop(),
    go: await goIdleSampler.stop(),
    kubectl_top: getKubectlTopSnapshot(),
  };
  fs.writeFileSync(path.join(runDir, 'idle_metrics.json'), JSON.stringify(idleMetrics, null, 2));
  log(
    `Idle -> TS: ${idleMetrics.ts.cpu_millicores.avg}mCPU / ${idleMetrics.ts.ram_mib.avg}MiB | Go: ${idleMetrics.go.cpu_millicores.avg}mCPU / ${idleMetrics.go.ram_mib.avg}MiB`,
  );

  // 5. Concurrency Sweep + Sustained Full-Load Benchmark (one runtime at a time!)
  const loadResults = {
    ts: { sweep: {}, full_load: {}, summary: {} },
    go: { sweep: {}, full_load: {}, summary: {} },
  };

  for (const rt of ['ts', 'go']) {
    const appLabel = `nextjs-${rt}`;
    const baseUrl = urls[rt];
    log(`\n================ BENCHMARKING ${appLabel.toUpperCase()} ================`);

    for (const [tierName, tier] of Object.entries(TIERS)) {
      log(`--- [${rt.toUpperCase()}] Concurrency sweep: ${tierName} (${tier.concurrencies.join(', ')}) ---`);
      const sweepEntries = [];
      const targetUrl = `${baseUrl}${tier.path}`;

      for (const c of tier.concurrencies) {
        const restartsBefore = getPodRestarts(appLabel);
        const sampler = startCgroupSampler(appLabel);
        const lg = await runLoadgen({
          url: targetUrl,
          mode: tierName,
          concurrency: c,
          durationSec: tier.durationSec,
          warmupSec: 1,
          timeoutSec: tier.timeoutSec,
        });
        const resources = await sampler.stop();
        const restartsAfter = getPodRestarts(appLabel);
        const podRestarted = restartsAfter > restartsBefore;

        sweepEntries.push({
          concurrency: c,
          load: lg,
          resources,
          pod_restarted: podRestarted,
        });

        log(
          `  [${rt}/${tierName}] C=${String(c).padStart(3)} | RPS=${lg.success_rps.toFixed(1).padStart(7)} | p50=${lg.latency_ms.p50.toFixed(1)}ms p95=${lg.latency_ms.p95.toFixed(1)}ms p99=${lg.latency_ms.p99.toFixed(1)}ms | err=${lg.error_rate_pct.toFixed(1)}% | CPU=${resources.cpu_millicores.avg.toFixed(0)}m (thr ${resources.throttled_pct.avg.toFixed(0)}%) RAM=${resources.ram_mib.max.toFixed(1)}MiB`,
        );

        await sleep(1500);

        if (podRestarted) {
          log(`  WARNING: ${appLabel} restarted during C=${c}! Waiting for recovery...`);
          await waitForDeploymentAndLB(appLabel);
          break;
        }
        if (lg.error_rate_pct >= 50) {
          log(`  Stopping ${tierName} sweep for ${rt} early (error rate >= 50%).`);
          break;
        }
      }

      loadResults[rt].sweep[tierName] = sweepEntries;

      // Compute concurrency limit & peak RPS summary for this tier
      let peakRps = 0;
      let peakRpsConcurrency = 0;
      let maxZeroErrC = 0;
      let maxSloC = 0;
      let breakingC = null;

      for (const e of sweepEntries) {
        if (e.load.success_rps > peakRps) {
          peakRps = e.load.success_rps;
          peakRpsConcurrency = e.concurrency;
        }
        if (e.load.error_rate_pct === 0 && !e.pod_restarted) {
          maxZeroErrC = e.concurrency;
        }
        if (
          e.load.error_rate_pct < 1.0 &&
          e.load.latency_ms.p95 <= tier.sloP95Ms &&
          !e.pod_restarted
        ) {
          maxSloC = e.concurrency;
        }
        if (breakingC === null && (e.load.error_rate_pct >= 1.0 || e.pod_restarted)) {
          breakingC = e.concurrency;
        }
      }

      loadResults[rt].summary[tierName] = {
        slo_p95_ms: tier.sloP95Ms,
        peak_success_rps: Number(peakRps.toFixed(2)),
        peak_rps_concurrency: peakRpsConcurrency,
        max_zero_error_concurrency: maxZeroErrC,
        max_slo_concurrency: maxSloC,
        breaking_concurrency: breakingC,
      };

      // Sustained full-load test for CPU/RAM measurement under heavy load
      log(
        `--- [${rt.toUpperCase()}] Sustained full load: ${tierName} (C=${tier.fullLoadConcurrency}, ${FULL_LOAD_DURATION_SEC}s) ---`,
      );
      const flSampler = startCgroupSampler(appLabel);
      const flLoad = await runLoadgen({
        url: targetUrl,
        mode: tierName,
        concurrency: tier.fullLoadConcurrency,
        durationSec: FULL_LOAD_DURATION_SEC,
        warmupSec: 2,
        timeoutSec: tier.timeoutSec,
      });
      const flResources = await flSampler.stop();
      loadResults[rt].full_load[tierName] = {
        concurrency: tier.fullLoadConcurrency,
        duration_sec: FULL_LOAD_DURATION_SEC,
        load: flLoad,
        resources: flResources,
        kubectl_top: getKubectlTopSnapshot(),
      };
      log(
        `  [${rt}/${tierName} FULL LOAD] RPS=${flLoad.success_rps.toFixed(1)} | p50=${flLoad.latency_ms.p50.toFixed(1)}ms p95=${flLoad.latency_ms.p95.toFixed(1)}ms | CPU avg=${flResources.cpu_millicores.avg.toFixed(0)}m max=${flResources.cpu_millicores.max.toFixed(0)}m (thr ${flResources.throttled_pct.avg.toFixed(0)}%) | RAM avg=${flResources.ram_mib.avg.toFixed(1)}MiB max=${flResources.ram_mib.max.toFixed(1)}MiB`,
      );
      await sleep(3000);
    }
  }

  fs.writeFileSync(path.join(runDir, 'load_results.json'), JSON.stringify(loadResults, null, 2));

  // Update benchmark/latest symlink
  const latestLink = path.join(ROOT_DIR, 'benchmark', 'latest');
  try {
    fs.unlinkSync(latestLink);
  } catch {
    // ignore
  }
  fs.symlinkSync(path.join('runs', runId), latestLink);

  log(`\nBenchmark run '${runId}' data collection complete!`);
  console.log(`RUN_DIR=${runDir}`);
}

main().catch((err) => {
  console.error('BENCHMARK FAILED:', err);
  process.exit(1);
});
