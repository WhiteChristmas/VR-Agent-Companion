import {test} from "node:test"
import assert from "node:assert/strict"
import {execFileSync} from "node:child_process"
import {readFileSync, existsSync} from "node:fs"
import {fileURLToPath} from "node:url"
import {dirname,resolve} from "node:path"

const root = resolve(dirname(fileURLToPath(import.meta.url)), "..")
const read = f => readFileSync(resolve(root,f),"utf8")
test("release metadata matches both clients, project guidance and changelog",()=>{
  const android=read("app/build.gradle.kts")
  const version=android.match(/versionName = "([^"]+)"/)[1]
  const code=android.match(/versionCode = (\d+)/)[1]
  const lock=JSON.parse(read("desktop/package-lock.json"))
  for(const v of [lock.version,lock.packages[""].version,JSON.parse(read("desktop/package.json")).version]){
    assert.equal(v,version)
  }
  const line=read("AGENTS.md").split("\n").find(x=>x.includes("Current Version"))
  assert.ok(line.includes(version)&&line.includes("versionCode = "+code))
  assert.ok(read("CHANGELOG.md").includes("## "+version+" "))
})

test("contributor documentation links resolve locally",()=>{
  for(const file of ["README.md","CONTRIBUTING.md","DEVELOPMENT.md","ROADMAP.md","ASSETS.md","SECURITY.md","CHANGELOG.md"]){
    for(const [,link] of read(file).matchAll(/\]\(([^)\s#]+)(?:#[^)]*)?\)/g)){
      if(!/^[a-z]+:/i.test(link))assert.ok(existsSync(resolve(root,link)),file+" → "+link)
    }
  }
})

test("private assets, configuration and generated packages stay out of Git",()=>{
  const files=execFileSync("git",["ls-files","-z"],{cwd:root,encoding:"utf8"}).split("\0")
  const privatePath=/(^|\/)(\.env(?!\.example$)(\.|$)|local\.properties$|[^/]+\.(apk|jks|keystore|sqlite3|pem|pfx)$)|^bridge\/(data|models|\.venv)\/|^app\/src\/main\/assets\/(.+-portrait\.glb|naiwa-animated.*\.glb|naiwa-refined\.glb|nailong-laugh\.mp3)$/i
  assert.deepEqual(files.filter(f=>privatePath.test(f)),[])
})

for(const role of ["whale","dragon"]){
  test(role+" original or optional local model has valid animation and texture data",()=>{
    const base=resolve(root,"app/src/main/assets",role)
    const local=existsSync(base+"-portrait.glb")
    const buf=readFileSync(base+(local?"-portrait":"")+".glb")
    assert.equal(buf.toString("ascii",0,4),"glTF")
    assert.equal(buf.readUInt32LE(8),buf.length)
    const end=20+buf.readUInt32LE(12)
    const doc=JSON.parse(buf.toString("utf8",20,end))
    const prim=doc.meshes[0].primitives[0]
    if(local){
      assert.ok(doc.images[0].mimeType.startsWith("image/"))
      assert.ok(doc.accessors[prim.indices].count<=360000)
      assert.ok(read("desktop/index.html").includes("connect-src 'self' blob:"))
      if(role==="dragon")return
    }
    const animations=new Set(doc.animations.map(a=>a.name))
    for(const name of ["idle","talk","listen","think","wave","jawLevel"])assert.ok(animations.has(name),name)
    const weights=doc.accessors[prim.attributes.WEIGHTS_0]
    const view=doc.bufferViews[weights.bufferView]
    const offset=end+8+(view.byteOffset||0)+(weights.byteOffset||0)
    assert.equal(weights.componentType,5126)
    for(let i=0;i<weights.count;i++){
      let sum=0
      for(let j=0;j<4;j++)sum+=buf.readFloatLE(offset+16*i+4*j)
      assert.ok(Math.abs(1-sum)<.0001)
    }
  })
}
