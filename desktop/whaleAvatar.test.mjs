import test from "node:test"
import assert from "node:assert/strict"
import {readFileSync} from "node:fs"
import {createHash} from "node:crypto"
import {fileURLToPath} from "node:url"

// The real loader, mixer, skeleton, morph targets, pointer handlers and draw
// loop run in memory. No GPU, WebView, audio device or model service required.
const asset=process.env.WHALE_DESKTOP_GLB
test("whale avatar plays two turns, taps, seated exit and wake on the local GLB",{
  skip:asset?false:"set WHALE_DESKTOP_GLB to the local desktop trial GLB",
  timeout:30000
},async t=>{
  const bytes=readFileSync(asset)
  const binary=bytes.buffer.slice(bytes.byteOffset,bytes.byteOffset+bytes.byteLength)
  const {buildSync}=await import("esbuild")
  // Replace the browser boundaries only. Expose the same animation clock used
  // by the desktop preview, so that tests don't need to wait on wall time.
  const source=readFileSync(new URL("./Avatar.jsx",import.meta.url),"utf8")
    .replace(/^import React.*$/m,"")
    .replace("new THREE.WebGLRenderer","new Renderer")
    .replace("      draw(0)",`      inspect({draw,act,latest,onPet,headMeshes,previewVowels,
      state:()=>({clip:active?.getClip().name,exit:seatExit?.name,x:eyeX})})`)
  const code=buildSync({stdin:{
    contents:source+'\nAvatar({pet:{state:"idle"},modelFile:"whale.glb",onPreview:report})',
    resolveDir:fileURLToPath(new URL(".",import.meta.url)),loader:"jsx"
  },format:"iife",bundle:true,write:false}).outputFiles[0].text
  const events={}
  const document={hidden:false,addEventListener(type,fn){events[type]=fn}}
  const el={...document,clientWidth:320,clientHeight:400,
    getBoundingClientRect(){return {left:0,top:0,width:320,height:400}},
    appendChild(){},setPointerCapture(){}
  }
  let refs=0,reads=0,hooks
  const host={
    inspect:value=>{hooks=value},document,self:{URL},devicePixelRatio:1,
    React:{createElement(){}},useState:v=>[v,()=>{}],useEffect:fn=>fn(),
    useRef:value=>({current:refs++===0?el:value}),
    Renderer:class {
      capabilities={getMaxAnisotropy:()=>1}
      setPixelRatio(){} setSize(){} render(){}
    },
    requestAnimationFrame(){},ResizeObserver:class {observe(){}},
    createImageBitmap:async()=>({width:1,height:1}),
    fetch(url,...args){
      if(url==="whale.glb"){
        reads++
        return Promise.resolve({ok:true,arrayBuffer:async()=>binary})
      }
      assert.match(String(url),/^blob:/,"only embedded textures are supported")
      return fetch(url,...args)
    }
  }
  const app=await new Promise((resolve,reject)=>{
    // The program is compiled from tracked source. GLB data is passed as bytes.
    new Function(...Object.keys(host),"report",code)(...Object.values(host),info=>{
      if(info.phase==="failed")reject(Error("Failed to load trial GLB"))
      if(info.phase==="ready")resolve({...hooks,info})
    })
  })
  assert.equal(reads,1)
  assert.equal(app.info.sha256,createHash("sha256").update(bytes).digest("hex"))
  t.after(()=>{document.hidden=true;events.visibilitychange()})
  const {latest,onPet,headMeshes,previewVowels}=app
  const face=headMeshes.find(m=>previewVowels.every(v=>m.morphTargetDictionary[v]!=null))
  assert.ok(face,"expected five vowel targets on one face mesh")
  let now=0
  function sample(frames=1){
    for(let i=0;i<frames;i++)app.draw(now+=1000/30)
    const mouth=Math.max(...previewVowels.map(v=>face.morphTargetInfluences[face.morphTargetDictionary[v]]))
    return {...app.state(),mouth}
  }
  function mood(state,action){
    const previous=latest.current
    latest.current={state,action}
    onPet.current(latest.current,previous)
  }
  function click(x,y){
    const e={button:0,pointerId:5,isPrimary:true,clientX:160+384*x,clientY:200+384*y,stopPropagation(){}}
    for(const type of ["pointerdown","pointerup","click"])events[type]({...e,type})
  }
  assert.equal(sample(8).clip,"idle")
  for(const gesture of [undefined,"hug"]){
    mood("listening","hug")
    click(0,-.32)
    assert.equal(sample(8).clip,"listen")
    mood("recognizing")
    assert.equal(sample(2).clip,"listen")
    mood("thinking")
    assert.ok(sample(14).x>.3)
    assert.ok(Math.abs(sample(22).x)<.01)
    mood("speaking",gesture)
    assert.ok(sample(3).mouth>.4)
    if(gesture){
      assert.equal(sample(30).mouth,0)
      assert.ok(sample(7).mouth>.3)
    }
    mood("listening")
    assert.equal(sample().clip,"listen")
    assert.equal(sample().mouth,0)
    assert.equal(sample(8).mouth,0)
  }
  mood("idle")
  sample(9)
  for(const [x,y,...reactions] of [[0,-.32,"wink","pat","laugh"],
    [.12,-.16,"shy","bashfulTurn","curiousLean"],[.19,0,"hello","offerHands","tailGreeting"]]){
    for(const reaction of reactions){
      click(x,y)
      assert.equal(sample(3).clip,reaction)
      assert.equal(sample(119).clip,"idle")
    }
  }
  app.act.current("sitSeiza",true)
  sample(150)
  click(0,-.32)
  assert.equal(sample(3).exit,"wave")
  assert.equal(sample(10).clip,"wave")
  document.hidden=true
  events.visibilitychange()
  document.hidden=false
  events.visibilitychange()
  assert.equal(sample(4).clip,"idle")
})
