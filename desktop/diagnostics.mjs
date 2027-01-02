const roles={"avatar.glb":"奶蛙","whale.glb":"DeepSeek 大肥鱼","dragon.glb":"GPT 龙娘"}
const variants={
  original:"基础版",animated:"经典装扮",desktop:"电脑版",portrait:"头显版",
  unpaired:"两端配对未通过，已回退到头显版",orphan:"缺少头显模型，已回退到基础版"
}
const phases={loading:"正在加载",cancelled:"已中断加载",failed:"加载失败"}

// Use the same bytes for the digest and GLTFLoader. No second read of a large GLB.
export async function loadPreview(file,signal,parse) {
  const response=await fetch(file,{signal})
  if(!response.ok)throw Error("Preview unavailable")
  const bytes=await response.arrayBuffer()
  signal.throwIfAborted()
  let sha256=null
  try {
    const hash=await crypto.subtle.digest("SHA-256",bytes)
    sha256=Array.from(new Uint8Array(hash),n=>n.toString(16).padStart(2,"0")).join("")
  } catch { /* An unavailable digest must not disable the preview. */ }
  signal.throwIfAborted()
  return {g:await parse(bytes),sha256}
}

// GLTFLoader may still finish parsing after the view that requested it went away.
// Several primitives can share each GPU resource and the same decoded image.
export function disposePreview(model) {
  const resources=new Set(),images=new Set()
  model?.traverse(node=>{
    if(!node.isMesh)return
    resources.add(node.geometry)
    if(node.skeleton)resources.add(node.skeleton)
    for(const material of [node.material].flat()){
      resources.add(material)
      for(const value of Object.values(material))if(value?.isTexture){
        resources.add(value)
        if(value.image?.close)images.add(value.image)
      }
    }
  })
  for(const resource of resources)resource.dispose()
  for(const bitmap of images)bitmap.close()
}

export function previewInfo(file,g,sha256) {
  const extras=g.parser.json.asset.extras
  const version=file==="whale.glb"&&typeof extras?.remaster==="string"
    ?/^Whale portrait study (\d{1,3}(?:\.\d{1,2})?)$/.exec(extras.remaster)?.[1]:null
  return {file,phase:"ready",sha256,version,portrait:Boolean(extras?.source),vrm:Boolean(extras?.vrm),stationary:!g.animations.length}
}

// Render and copy the same restricted values. Never include arbitrary GLB metadata,
// device/bridge state, exception text, or a local path.
export function previewLine(build,preview) {
  if(!Object.hasOwn(roles,preview?.file))return "尚未预览"
  const {file,phase,sha256,version}=preview
  const parts=[roles[file]]
  if(phase!=="ready")return parts.concat(Object.hasOwn(phases,phase)?phases[phase]:"状态未知").join(" · ")
  const expected=build.models?.[file]
  const hasHash=typeof sha256==="string"&&/^[a-f0-9]{64}$/.test(sha256)
  if(file==="whale.glb"&&typeof version==="string"&&/^\d{1,3}(?:\.\d{1,2})?$/.test(version))parts.push("V"+version)
  if(expected&&hasHash){
    if(expected.sha256!==sha256)parts.push("文件与构建时不同")
    else if(Object.hasOwn(variants,expected.kind))parts.push(variants[expected.kind])
  }
  parts.push(preview.stationary?"已加载静态模型":"已加载动画模型","SHA-256 "+(hasHash?sha256.slice(0,12):"未知"))
  return parts.join(" · ")
}

export function diagnosticLines(build,preview) {
  const version=/^\d+\.\d+\.\d+$/.test(build.version)?build.version:"未知"
  const code=Number.isSafeInteger(build.code)&&build.code>0?build.code:"未知"
  const revision=/^[a-f0-9]{12}$/.test(build.revision)?build.revision:"未知"
  const state=build.tree==="clean"?"无本地改动":build.tree==="dirty"?"含本地改动":"工作区状态未知"
  return [
    "Windows · "+version+" · 构建 "+code+" · 源码提交 "+revision+" · "+state,
    "最近一次电脑预览 · "+previewLine(build,preview)
  ]
}
