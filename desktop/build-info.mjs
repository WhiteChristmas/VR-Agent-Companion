import {execFileSync} from "node:child_process"
import {createHash} from "node:crypto"
import {existsSync,readFileSync} from "node:fs"
import {join} from "node:path"

// A trial directory may be inside another checkout. Never inherit its Git identity.
export function sourceStamp(root, env=process.env) {
  const unknown={revision:null,tree:"unknown"}
  if(!existsSync(join(root,".git"))){
    const revision=env.SAC_BUILD_REVISION
    if(!/^(?:[0-9a-f]{12}|[0-9a-f]{40})$/i.test(revision))return unknown
    const tree=["clean","dirty"].includes(env.SAC_BUILD_TREE)?env.SAC_BUILD_TREE:"unknown"
    return {revision:revision.slice(0,12).toLowerCase(),tree}
  }
  const git=(...args)=>execFileSync("git",["--no-optional-locks",...args],{
    cwd:root,encoding:"utf8",stdio:["ignore","pipe","ignore"],timeout:5000,windowsHide:true
  }).trim()
  try {
    const sha=git("rev-parse","--verify","HEAD")
    if(!/^[0-9a-f]{40}$/.test(sha))return unknown
    const revision=sha.slice(0,12)
    try {return {revision,tree:git("status","--porcelain")?"dirty":"clean"}}
    catch {return {revision,tree:"unknown"}}
  } catch {return unknown}
}

export function buildInfo(root, selected=[]) {
  const gradle=readFileSync(join(root,"app/build.gradle.kts"),"utf8")
  const version=JSON.parse(readFileSync(join(root,"desktop/package.json"),"utf8")).version
  const code=Number(gradle.match(/^\s*versionCode\s*=\s*(\d+)\s*$/m)?.[1])
  if(!Number.isSafeInteger(code)||code<=0||gradle.match(/^\s*versionName\s*=\s*"([^"]+)"/m)?.[1]!==version)
    throw Error("Check desktop version against app/build.gradle.kts")
  const models={}
  for(const entry of selected){
    const match=/^(avatar|whale|dragon)\.glb=(original|animated|desktop|portrait|unpaired|orphan)$/.exec(entry)
    if(!match)throw Error("Unexpected preview model selection")
    const file=match[1]+".glb"
    const sha256=createHash("sha256").update(readFileSync(join(root,"desktop/build/ui",file))).digest("hex")
    models[file]={kind:match[2],sha256}
  }
  return {version,code,...sourceStamp(root),models}
}
