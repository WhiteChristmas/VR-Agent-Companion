import test from "node:test"
import assert from "node:assert/strict"
import {createHash} from "node:crypto"
import {fileURLToPath} from "node:url"
import {sourceStamp,buildInfo} from "./build-info.mjs"
import {diagnosticLines,previewLine,previewInfo,loadPreview,disposePreview} from "./diagnostics.mjs"

const desktop=fileURLToPath(new URL(".",import.meta.url))
const root=fileURLToPath(new URL("..",import.meta.url))
const build={version:"6.1.0",code:36}
const sha256="a".repeat(64)
const whale=(remaster,animations=[{}])=>previewInfo("whale.glb",{
  parser:{json:{asset:{extras:{remaster,source:"private",vrm:true}}}},animations
},sha256)

test("isolated builds only accept a supplied revision, never the enclosing working tree",()=>{
  const stamp=(revision,tree)=>sourceStamp(desktop,{SAC_BUILD_REVISION:revision,SAC_BUILD_TREE:tree})
  const github=stamp("403012f81834d959f901b0006b958add5ad8eb4f","clean")
  const review=stamp("CE29064A3EFB","dirty")
  assert.deepEqual(github,{revision:"403012f81834",tree:"clean"})
  assert.deepEqual(review,{revision:"ce29064a3efb",tree:"dirty"})
  assert.notEqual(diagnosticLines({...build,...github})[0],diagnosticLines({...build,...review})[0])
  for(const revision of [undefined,"secret/403012f81834","403012f81834\n","a".repeat(39)]){
    assert.deepEqual(stamp(revision,"clean"),{revision:null,tree:"unknown"})
  }
  assert.equal(stamp(github.revision,"anything").tree,"unknown")
})

test("the build includes the shared numeric version and rejects arbitrary selection paths",()=>{
  const info=buildInfo(root)
  assert.match(info.version,/^\d+\.\d+\.\d+$/)
  assert.ok(info.code>0)
  assert.throws(()=>buildInfo(root,["../whale.glb=desktop"]),/Unexpected/)
})

test("preview identifies the parsed edition, mode and digest and detects a changed GLB",()=>{
  const known={...build,models:{"whale.glb":{kind:"desktop",sha256}}}
  for(const edition of ["19","55","56.1"]){
    const line=previewLine(known,whale("Whale portrait study "+edition))
    assert.ok(line.includes("V"+edition+" · 电脑版 · 已加载动画模型 · SHA-256 aaaaaaaaaaaa"))
  }
  const changed={...whale("Whale portrait study 19"),sha256:"b".repeat(64)}
  assert.match(previewLine(known,changed),/文件与构建时不同.*bbbbbbbbbbbb/)
  assert.doesNotMatch(previewLine(known,changed),/电脑版/)
  const fallback={...build,models:{"whale.glb":{kind:"unpaired",sha256}}}
  assert.match(previewLine(fallback,whale(null,[])),/已回退到头显版.*已加载静态模型/)
  const orphan={...build,models:{"whale.glb":{kind:"orphan",sha256}}}
  assert.match(previewLine(orphan,whale(null)),/已回退到基础版.*已加载动画模型/)
  assert.match(previewLine(known,{...changed,sha256:null}),/SHA-256 未知/)
  assert.match(previewLine({...build,models:{"avatar.glb":{kind:"original",sha256}}},
    {file:"avatar.glb",sha256,phase:"ready",stationary:true}),/奶蛙.*基础版.*静态/)
})

test("only safe build and preview values can be copied, including when loads fail or stop",()=>{
  const sensitive="C:\\private\\1234 apiKey abc123 192.0.2.1"
  const bad={revision:sensitive,code:sensitive,version:sensitive,tree:sensitive,deviceId:sensitive}
  const preview=whale("Whale portrait study 19 "+sensitive)
  const report=diagnosticLines(bad,preview).join("\n")
  assert.doesNotMatch(report,/V19|private|apiKey|192\.0\.2\.1/)
  assert.match(report,/源码提交 未知 · 工作区状态未知/)
  assert.equal(previewLine(build,{...preview,file:sensitive}),"尚未预览")
  for(const [phase,text] of [["loading","正在加载"],["failed","加载失败"],["cancelled","已中断加载"]]){
    const current={...preview,phase,file:"dragon.glb",error:sensitive}
    assert.equal(previewLine(build,current),"GPT 龙娘 · "+text)
  }
})

test("hashes exactly the bytes sent to the loader once and rejects missing or cancelled loads",async t=>{
  const bytes=Uint8Array.of(0,1,2,3).buffer
  const controller=new AbortController()
  const request=t.mock.method(globalThis,"fetch",async()=>({ok:true,arrayBuffer:async()=>bytes}))
  const parse=t.mock.fn(async b=>b)
  const run=()=>loadPreview("avatar.glb",controller.signal,parse)
  const result=await run()
  assert.equal(request.mock.callCount(),1)
  assert.equal(result.g,bytes)
  assert.equal(result.sha256,createHash("sha256").update(new Uint8Array(bytes)).digest("hex"))
  request.mock.mockImplementationOnce(async()=>({ok:false}))
  await assert.rejects(run(),/unavailable/)
  controller.abort()
  await assert.rejects(run(),{name:"AbortError"})
  assert.equal(parse.mock.callCount(),1)
})

test("preview cleanup disposes shared resources and closes each bitmap once",t=>{
  const disposable=()=>({dispose:t.mock.fn()})
  const geometry=disposable(),skeleton=disposable(),image={close:t.mock.fn()}
  const map={...disposable(),isTexture:true,image},normalMap={...disposable(),isTexture:true,image}
  const material={...disposable(),map,normalMap}
  const mesh={isMesh:true,geometry,skeleton,material}
  disposePreview({traverse:visit=>[mesh,{...mesh,material:[material]}].forEach(visit)})
  for(const resource of [geometry,skeleton,material,map,normalMap])assert.equal(resource.dispose.mock.callCount(),1)
  assert.equal(image.close.mock.callCount(),1)
})
