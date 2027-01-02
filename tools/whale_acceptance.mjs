// Same-headset review. This command never installs packages or starts a device.
import {execFileSync} from "node:child_process"
import {lstatSync, mkdirSync, readFileSync, writeFileSync} from "node:fs"
import {join, resolve} from "node:path"
import {fileURLToPath} from "node:url"
import {parseArgs} from "node:util"
import {compareTrials} from "./compare_whale_trials.mjs"
import {deliveryVersions} from "./whale_mobile.mjs"

function runOrder(candidate) {
  if (![35, 40, 45, 50, 51, 52, 53, 54, 55].includes(candidate) || !deliveryVersions.includes(String(candidate))) throw Error()
  return [19, candidate, 19, candidate, 19, candidate]
}
const reviewItems = [
  "sameHeadset", "sameScene", "desktopScale", "lifeSize", "closeUp", "sideAndRear",
  "stereo", "eyelids", "fingers", "lace", "hair", "tailRoot", "sitStand",
  "noClipping", "noFlicker", "noStutter", "dragRelease", "touch", "buttons",
  "interrupt", "roleSwitch", "sleepWake", "lipSync", "noResidualSpeech",
]
const positive = x => Number.isFinite(x) && x > 0
const sha = x => typeof x === "string" && /^[0-9a-f]{64}$/.test(x)
const conditions = {
  commit: x => typeof x === "string" && /^[0-9a-f]{40}$/.test(x),
  platform: x => x === "picoDevice",
  os: x => typeof x === "string" && /^\d+(?:\.\d+){1,4}$/.test(x),
  refreshHz: x => positive(x) && x >= 1,
  targetFps: x => positive(x) && x >= 1,
  brightnessPct: x => Number.isFinite(x) && x >= 0 && x <= 100,
  heightM: x => Number.isFinite(x) && x >= .25 && x <= 1.65,
  startup: x => x === "cold",
  renderSource: x => ["picoProfiler", "systemTrace"].includes(x),
  renderWindowMs: x => Number.isSafeInteger(x) && x >= 10000,
  peakRssSource: x => ["VmHWM", "rssTrace"].includes(x),
}
const metrics = ["firstVisibleMs", "renderP50Ms", "renderP95Ms", "droppedFrames", "peakRssKiB"]
const empty = keys => Object.fromEntries(keys.map(k => [k, null]))
const round = n => Number(n.toFixed(4))
export function acceptanceForm(candidate = 35) {
  return {
    schema: 1,
    review: empty(reviewItems),
    runs: runOrder(candidate).map(version => ({
      version, trialId: null, apkSha256: null, ...empty(Object.keys(conditions)),
      fallback: null, firstVisibleMs: null, frameMs: [],
      droppedFrames: null, peakRssKiB: null,
    })),
  }
}

function observed(run, key, missing) {
  const {frameMs, firstVisibleMs, droppedFrames, peakRssKiB, renderWindowMs} = run
  const before = missing.length
  if (!positive(firstVisibleMs)) missing.push(key + "firstVisibleMs")
  if (!Number.isSafeInteger(peakRssKiB) || peakRssKiB <= 0) missing.push(key + "peakRssKiB")
  if (!Number.isSafeInteger(droppedFrames) || droppedFrames < 0) missing.push(key + "droppedFrames")
  if (!Array.isArray(frameMs) || frameMs.length < 60 ||
      !frameMs.every(ms => positive(ms) && ms <= renderWindowMs)) missing.push(key + "frameMs")
  if (missing.length !== before) return null
  const sorted = [...frameMs].sort((a,b) => a-b)
  const pct = p => sorted[Math.ceil(p * sorted.length / 100) - 1]
  return {firstVisibleMs, renderP50Ms:pct(50), renderP95Ms:pct(95), droppedFrames, peakRssKiB,
    samples:sorted.length, renderWindowMs}
}

function stamped(output) {
  const prefix = "INSTRUMENTATION_RESULT: whaleMeasurement="
  const record = output.split(/\r?\n/).map(line => line.trim()).find(line => line.startsWith(prefix))
  return JSON.parse(record.slice(prefix.length))
}

function comparison(a, b, fps, version) {
  const label = "V" + version
  const numbers = metrics.map(metric => ({
    metric, V19:a[metric], [label]:b[metric], delta:round(b[metric] - a[metric]),
  }))
  const baseline = a.renderP95Ms, candidate = b.renderP95Ms
  // Compare unrounded measurements. Exactly 10% and exactly one budget are allowed.
  const overBudget = candidate > 1000 / fps
  const regressed = candidate > baseline * 1.1
  return {
    numbers, samples:{V19:a.samples, [label]:b.samples}, budgetMs:round(1000 / fps),
    p95ChangePct:round((candidate / baseline - 1) * 100),
    overBudget, regressed, flag:overBudget || regressed,
  }
}

/** Only the known numeric outputs and fixed reason codes may leave this function. */
export function reviewWhale(form, packages, logs, candidate = 35) {
  const versions = runOrder(candidate)
  const fail = [], missing = [], rounds = []
  if (form?.schema !== 1 || !Array.isArray(form.runs) || form.runs.length !== versions.length) {
    return {status:"incomplete", missing:["sixRuns"], fail, rounds}
  }
  for (const item of reviewItems) {
    const status = form.review?.[item]
    if (status === "fail") fail.push("review." + item)
    else if (status !== "pass") missing.push("review." + item)
  }
  const a = packages?.[19], b = packages?.[candidate]
  for (const v of [19, candidate]) {
    const pkg = packages?.[v]
    if (!pkg) missing.push("package.v" + v)
    else if (![pkg.sha256, pkg.portrait, pkg.code].every(sha)) fail.push("package.v" + v)
  }
  if (a && b && (a.code !== b.code || a.portrait === b.portrait || a.sha256 === b.sha256)) {
    fail.push("package.identity")
  }

  let lastId = 0n
  const data = versions.map((version, i) => {
    const run = form.runs[i] ?? {}
    const key = `run${i+1}.`
    if (run.version !== version) fail.push(key + "order")
    if (run.fallback === true) fail.push(key + "fallback")
    else if (run.fallback !== false) missing.push(key + "fallback")
    for (const [field, valid] of Object.entries(conditions)) {
      if (!valid(run[field])) missing.push(key + field)
      else if (i && form.runs[0]?.[field] !== run[field]) fail.push(key + field)
    }
    if (positive(run.refreshHz) && run.targetFps > run.refreshHz) fail.push(key + "targetFps")
    if (!sha(run.apkSha256)) missing.push(key + "apkSha256")
    else if (packages?.[version] && run.apkSha256 !== packages[version].sha256) fail.push(key + "apkSha256")
    const sampled = observed(run, key, missing)
    if (!logs?.[i]) missing.push(key + "instrumentation")
    else {
      try {
        const record = stamped(logs[i])
        if (typeof record.trialId !== "string" || !/^[1-9]\d{0,18}$/.test(record.trialId) ||
            record.trialId !== run.trialId || BigInt(record.trialId) <= lastId) fail.push(key + "trialId")
        else lastId = BigInt(record.trialId)
        if (!sha(record.portraitSha256) || (packages?.[version] &&
            packages[version].portrait !== record.portraitSha256)) fail.push(key + "portrait")
      } catch {
        fail.push(key + "instrumentation")
      }
    }
    return sampled
  })
  const fps = form.runs[0]?.targetFps
  for (let i = 0; i < 6; i += 2) {
    const pair = {round:i/2+1}
    if (logs?.[i] && logs[i+1]) {
      try {
        pair.diagnostics = compareTrials(logs[i], logs[i+1], candidate)
      } catch {
        fail.push("pair" + pair.round + ".instrumentation")
      }
    }
    if (data[i] && data[i+1] && positive(fps)) {
      pair.render = comparison(data[i], data[i+1], fps, candidate)
    }
    rounds.push(pair)
  }
  const flaggedRounds = rounds.filter(pair => pair.render?.flag).length
  if (flaggedRounds >= 2) fail.push("p95")
  const peaks = [1,3,5].map(i => data[i]?.peakRssKiB)
  if (peaks[0] < peaks[1] && peaks[1] < peaks[2]) fail.push("growingPeakRss")
  const status = fail.length ? "hold" : missing.length ? "incomplete" : "readyForReview"
  return {status, fail, missing, flaggedRounds, rounds}
}

// Input names are fixed. Never follow user-provided paths, junctions or links,
// or print the contents of exceptions, APK metadata and raw instrumentation records.
const here = fileURLToPath(new URL(".", import.meta.url))
function localFolder(candidate, create) {
  let dir = resolve(here, "..")
  for (const part of ["build", "portraits", "v" + candidate, "acceptance"]) {
    dir = join(dir, part)
    if (create && !lstatSync(dir, {throwIfNoEntry:false})) mkdirSync(dir)
    if (!lstatSync(dir).isDirectory()) throw Error()
  }
  return dir
}

function localText(dir, file) {
  const path = join(dir, file)
  const stat = lstatSync(path, {throwIfNoEntry:false})
  if (!stat) return null
  if (!stat.isFile() || stat.nlink !== 1 || stat.size > 4 * 1024**2) throw Error()
  return readFileSync(path, "utf8").replace(/^\uFEFF/, "")
}

function main(args) {
  const {values, tokens} = parseArgs({args, tokens:true, options:{
    init:{type:"boolean"}, identity:{type:"boolean"}, check:{type:"boolean"},
    version:{type:"string", default:"35"},
  }})
  if (tokens.some(t => t.kind !== "option") || tokens.filter(t => t.name === "version").length > 1 ||
      tokens.filter(t => t.name !== "version").length > 1) throw Error()
  const candidate = Number(values.version)
  if (String(candidate) !== values.version) throw Error()
  const versions = runOrder(candidate)
  const dir = localFolder(candidate, values.init)
  if (values.init) {
    writeFileSync(join(dir, "observations.json"), JSON.stringify(acceptanceForm(candidate), null, 2)+"\n", {flag:"wx"})
    console.log(`Created build/portraits/v${candidate}/acceptance/observations.json`)
    return
  }
  const packages = JSON.parse(execFileSync("python", ["-I", "-B", join(here, "whale_apk_identity.py"),
    "--version", values.version],
    {encoding:"utf8", stdio:["ignore","pipe","ignore"]}))
  if (values.identity) {
    console.log(JSON.stringify(packages, null, 2))
    if (![19,candidate].every(v => sha(packages[v]?.portrait)) ||
        packages[19].code !== packages[candidate].code || packages[19].portrait === packages[candidate].portrait) {
      process.exitCode = 1
    }
    return
  }
  const form = JSON.parse(localText(dir, "observations.json"))
  const logs = versions.map((v, i) => localText(dir, `0${i+1}-v${v}.txt`))
  const report = reviewWhale(form, packages, logs, candidate)
  console.log(JSON.stringify(report, null, 2))
  if (report.status !== "readyForReview") process.exitCode = 1
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  try {
    main(process.argv.slice(2))
  } catch {
    console.error("Check --init / --identity / --check [--version 35|40|45|50|51|52|53|54|55], Python 3.11+ and local inputs. Existing files are never overwritten.")
    process.exitCode = 2
  }
}
