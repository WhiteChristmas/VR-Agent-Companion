// Offline QA for the private two-tier builds. Never export the supplied assets.
import assert from "node:assert/strict"
import {createHash} from "node:crypto"
import {readFileSync} from "node:fs"
import {deliveryFlags,legacyWhaleLod,whaleTriangles} from "./whale_mobile.mjs"
import {restorePicoChannels} from "./whale_pico_channels.mjs"

const hash=b=>createHash("sha256").update(b).digest("hex")
const trial=process.argv[2]
assert.ok(!trial || (deliveryFlags.includes(trial) && process.argv.length===3),
  "Usage: node tools/check_portraits.mjs ["+deliveryFlags.join(" | ")+"]")
const root=trial && "build/portraits/"+trial.slice(2)
for(const role of trial?["whale"]:["whale","dragon"]){
  const mobile=readFileSync((trial?root+"/headset/":"app/src/main/assets/")+role+"-portrait.glb")
  const path=(trial?root+"/desktop/":"build/portraits/")+role+"-desktop.glb"
  const pc=readFileSync(path)
  assert.equal(readFileSync(path+".sha256","utf8").trim(),hash(mobile)+" "+hash(pc))
  let texture,clips,rigHash
  for(const [target,b] of [["headset",mobile],["desktop",pc]]){
    const end=20+b.readUInt32LE(12)
    const doc=JSON.parse(b.toString("utf8",20,end))
    assert.equal(b.readUInt32LE(8),b.length)
    if(trial){
      const restored = restorePicoChannels(doc)
      const version = Number(trial.slice(3))
      assert.equal(restored, version >= 51 && target === "headset" ? 64 : 0)
      if (version >= 52) {
        const grip = doc.asset.extras.greetingGrip
        assert.equal(new Set(grip).size, 10)
        const greeting = doc.animations.find(a => a.name === "tailGreeting")
        const rotations = greeting.channels.filter(c => c.target.path === "rotation")
          .map(c => doc.nodes[c.target.node].name)
        for (const name of grip) assert.ok(name.endsWith(".R") && rotations.includes(name), name)
      }
      if (version >= 53) {
        const {fold, hem, tail} = doc.asset.extras.clothRefinement
        assert.ok(fold.outer > 0 && fold.lining > 0 && fold.maxShiftMm < .035)
        assert.ok(hem.samples > 0 && hem.added === 0)
        assert.ok(tail.vertices > 0 && tail.peakMm < 24)
      }
      if (version >= 54) {
        const {headScale, Head, WhaleIris, Hair, standing} = doc.asset.extras.proportions54
        assert.equal(headScale, 1.067)
        assert.ok(Head > 15 && WhaleIris > 5 && Hair > 40)
        assert.equal(standing.shapedClips, 43)
        assert.deepEqual(standing.planted, ["idle", "listen", "talk"])
      }
      assert.equal(doc.asset.extras.remaster,"Whale portrait study "+trial.slice(3))
      assert.equal(doc.asset.extras.whaleDelivery,30)
      assert.equal(doc.asset.extras.profile,target)
      assert.equal(doc.asset.extras.vrm,true)
      if(Number(trial.slice(3))>=31.2){
        const {vertices,maxMm}=doc.asset.extras.turnClearance
        assert.ok(Number.isInteger(vertices)&&vertices>0&&maxMm>0&&maxMm<40)
      }
      if(Number(trial.slice(3))>=32){
        assert.deepEqual(doc.asset.extras.gestureChannels,{
          idle:4,listen:28,wave:26,hello:26,tailGreeting:26,think:27,
          offerHands:26,cheer:28,stretch:28,sitSeiza:4
        })
      }
      if(Number(trial.slice(3))>=34){
        const finish=doc.materials.filter(m=>m.extras?.whaleFinish===34)
        assert.deepEqual(finish.map(m=>m.name).sort(),[
          "Material_accessories","Material_hair","Material_lower_body","Material_upper_body",
          "Whale satin lining","WhalePearlTrim"
        ])
        assert.ok(doc.extensionsUsed.includes("KHR_materials_specular"))
        assert.ok(!doc.extensionsRequired?.includes("KHR_materials_specular"))
      }
      if(Number(trial.slice(3))>=31){
        const {silhouette}=doc.asset.extras
        assert.equal(silhouette.WhaleFace.fixedLipSeam,48)
        assert.ok(silhouette.jawWeight>=0&&silhouette.jawWeight<=1)
        const skirt=doc.meshes.find(m=>m.extras?.targetNames?.includes("SeatedDrape"))
        const layers=["SeatedDrape","ApronEase"]
        if(Number(trial.slice(3))>=50){
          layers.push("GreetingFold")
          const counts=doc.asset.extras.greetingFold
          assert.ok(counts["Outer skirt"]>0&&counts.Lining>0)
        }
        assert.deepEqual(skirt.extras.targetNames,layers)
        assert.deepEqual(skirt.weights,layers.map(()=>0))
        assert.equal(skirt.primitives.length,2)
        for(const part of skirt.primitives)assert.equal(part.targets.length,layers.length)
      }
      if(Number(trial.slice(3))>=31.1){
        const {reach,underarmVertices,elbowVertices}=doc.asset.extras
        assert.ok(Number.isInteger(underarmVertices)&&underarmVertices>0)
        assert.ok(Number.isInteger(elbowVertices)&&elbowVertices>0)
        for(const name of ["stretch","cheer","hello","puzzle","dance","shy","shrug","airHeart","tailGreeting"]){
          assert.ok(reach[name]?.length,"Missing clearance pass for "+name)
          const clip=doc.animations.find(c=>c.name===name)
          const rotations=clip.channels.filter(c=>c.target.path==="rotation")
          const clock=clip.samplers[rotations.find(c=>doc.nodes[c.target.node].name==="head").sampler].input
          for(const bone of reach[name]){
            const tracks=rotations.filter(c=>doc.nodes[c.target.node].name===bone)
            assert.equal(tracks.length,1,name+" "+bone)
            const sampler=clip.samplers[tracks[0].sampler]
            assert.equal(doc.accessors[sampler.output].type,"VEC4")
            assert.equal(doc.accessors[sampler.output].count,doc.accessors[clock].count)
            if(bone.startsWith("DS_hair_"))assert.equal(sampler.input,clock)
          }
        }
      }
    }
    if(role==="whale"&&doc.asset?.extras?.vrm===true){
      const bytes=i=>{
        const v=doc.bufferViews[i],start=end+8+(v.byteOffset||0)
        assert.ok(start+v.byteLength<=b.length)
        return b.subarray(start,start+v.byteLength)
      }
      const triTotal=whaleTriangles(doc,bytes)
      const names=(doc.animations||[]).map(a=>a.name)
      texture??=hash(bytes(doc.images[0].bufferView))
      clips??=names
      assert.deepEqual(names,clips)
      assert.equal(names.length,48)
      if(trial&&Number(trial.slice(3))>=40){
        const staggered = Number(trial.slice(3)) >= 55
        assert.deepEqual(doc.asset.extras.greetingStep,staggered?[40,128,0]:[47,46,0],"Greeting step in Blender axes")
        if (staggered) {
          assert.equal(doc.asset.extras.greetingTurn,10)
          const clip=doc.animations.find(c=>c.name==="tailGreeting")
          assert.ok(clip.samplers.every(s=>doc.accessors[s.input].count===125),"Uneven greeting clock")
          const passes=doc.asset.extras.rearDrape
          assert.equal(passes.length,6)
          assert.ok(passes.every(p=>p.added===0 && p.samples===24))
        }
      }
      if(trial&&Number(trial.slice(3))>=41){
        const greeting=doc.animations.find(c=>c.name==="tailGreeting")
        assert.equal(doc.asset.extras.greetingFingers,15)
        const joints=new Set(greeting.channels.filter(c=>c.target.path==="rotation").map(c=>doc.nodes[c.target.node].name))
        for(const joint of ["lower_arm.R","hand.R","thumb_proximal.R"])assert.ok(joints.has(joint),joint)
        for(const digit of ["index","middle","ring","little"])for(const part of ["proximal","intermediate","distal"]){
          const joint=digit+"_"+part+".R"
          assert.ok(joints.has(joint),joint)
        }
      }
      if(trial&&Number(trial.slice(3))>=44){
        for(const name of ["Bodice and sleeves","Visible skin","Legs and stockings"]){
          const region=doc.asset.extras.contour44[name]
          assert.ok(region.count>0&&region.peakMm>0&&region.peakMm<20,name)
        }
      }
      if(trial&&Number(trial.slice(3))>=45){
        const face=doc.asset.extras.portrait45
        assert.equal(typeof face.WhaleIris,"boolean")
        assert.equal(typeof face.WhaleFace,"boolean")
        assert.ok(face.weight>=0&&face.weight<=1)
        if(face.EA_aa!=null||face.EA_happy_mouth!=null)
          assert.ok(face.EA_aa>0&&face.EA_aa===face.EA_happy_mouth)
      }
      for(const req of ["airHeart","slowBlink","yawn","tiptoe","curiousLean","tailGreeting","shiftWeight","doubleWave","offerHands","bashfulTurn","report","idle","talk","listen","think","wave","sitSeiza","jawLevel","blinkLevel","gazeLevel","gazePitch"]){
        assert.ok(names.includes(req),"VRM missing clip "+req)
      }
      const hairParts=doc.meshes.flatMap(m=>m.primitives).filter(p=>doc.materials[p.material].name==="Material_hair")
      assert.equal(hairParts.length,1,"Hair should use one primitive")
      const hair=hairParts[0]
      const count=doc.accessors[hair.attributes.POSITION].count
      assert.ok(count>19206)
      if(trial&&Number(trial.slice(3))>=37){
        const {shoulderSupport}=doc.asset.extras
        assert.ok(Number.isInteger(shoulderSupport)&&shoulderSupport>0&&shoulderSupport<count)
        const skin=doc.skins[doc.nodes.find(n=>n.name==="Hair").skin]
        const joints=doc.accessors[hair.attributes.JOINTS_0],weights=doc.accessors[hair.attributes.WEIGHTS_0]
        assert.equal(joints.componentType,5121)
        assert.equal(weights.componentType,5126)
        const bones=bytes(joints.bufferView),values=bytes(weights.bufferView)
        const names=skin.joints.map(j=>doc.nodes[j].name)
        let blended=0
        for(let i=0;i<count;i++){
          let total=0,support=0,free=0
          for(let k=4*i;k<4*i+4;k++){
            const weight=values.readFloatLE(4*k)
            assert.ok(weight>=0&&weight<=1&&bones[k]<names.length)
            if(names[bones[k]]==="chest")support+=weight
            else if(names[bones[k]].startsWith("DS_hair_"))free+=weight
            total+=weight
          }
          assert.ok(Math.abs(total-1)<1e-5)
          if(support>.1&&free>.1)blended++
        }
        assert.ok(blended>0,"Missing shoulder / hair joint blends")
      }
      for(const attr of Object.values(hair.attributes))assert.equal(doc.accessors[attr].count,count)
      assert.ok(doc.accessors[hair.indices].max[0]<count)
      const irisNode=doc.nodes.find(n=>n.name==="WhaleIris")
      assert.equal(irisNode.skin,0)
      const iris=doc.meshes[irisNode.mesh].primitives[0]
      assert.equal(doc.materials[iris.material].name,"WhaleIris")
      assert.ok(doc.accessors[iris.attributes.POSITION].count>=150)
      const headMesh=doc.meshes.find(m=>m.extras?.targetNames?.includes("EA_blink"))
      assert.ok(headMesh&&headMesh.extras.targetNames.length>=20,"VRM missing Head morph targets")
      assert.ok(headMesh.extras.targetNames.includes("EA_aa"),"VRM missing EA_aa")
      const headNode=doc.nodes.find(n=>n.mesh!==undefined&&doc.meshes[n.mesh]===headMesh)
      if(trial){
        // Clip names alone won't catch a stale wrist curve or a dropped blink.
        const h=createHash("sha256")
        h.update(JSON.stringify([doc.animations,doc.nodes,doc.skins,headMesh,iris]))
        const include=i=>{
          const accessor=doc.accessors[i]
          h.update(JSON.stringify(accessor))
          h.update(bytes(accessor.bufferView))
        }
        for(const skin of doc.skins)include(skin.inverseBindMatrices)
        for(const clip of doc.animations)for(const s of clip.samplers){
          include(s.input)
          include(s.output)
        }
        // Full-geometry candidates must match across all mesh streams, including hair.
        const parts=legacyWhaleLod(trial.slice(3))?[...headMesh.primitives,iris]:doc.meshes.flatMap(m=>m.primitives)
        h.update(JSON.stringify(parts))
        for(const part of parts){
          include(part.indices)
          Object.values(part.attributes).forEach(include)
          for(const morph of part.targets||[])Object.values(morph).forEach(include)
        }
        const irisPaint = doc.materials[iris.material].pbrMetallicRoughness.baseColorTexture
        const disc = doc.images[doc.textures[irisPaint.index].source]
        assert.equal(disc.mimeType,"image/png")
        h.update(bytes(disc.bufferView))
        const coat=doc.materials[hair.material].pbrMetallicRoughness.baseColorTexture
        const crown=doc.images[doc.textures[coat.index].source]
        h.update(bytes(crown.bufferView))
        const digest=h.digest("hex")
        rigHash??=digest
        assert.equal(digest,rigHash,"V30 rig, geometry or animation drift between clients")
      }
      const headSkin=doc.skins[headNode.skin]
      const eyeLNode=doc.nodes.findIndex(n=>n.name==="eye.L")
      const eyeRNode=doc.nodes.findIndex(n=>n.name==="eye.R")
      const eyeLSkin=headSkin.joints.indexOf(eyeLNode)
      const eyeRSkin=headSkin.joints.indexOf(eyeRNode)
      assert.ok(eyeLSkin>=0&&eyeRSkin>=0,"VRM eye bones missing from head skin")
      const eyeJoints=doc.accessors[iris.attributes.JOINTS_0]
      const data=bytes(eyeJoints.bufferView)
      const ids=new Set()
      for(let i=0;i<eyeJoints.count;i++)ids.add(eyeJoints.componentType===5123?data.readUInt16LE(i*8):data[i*4])
      assert.deepEqual(ids,new Set([eyeLSkin,eyeRSkin]),"Iris mesh must follow both eye bones")
      const painted19=doc.asset.extras.remaster==="Whale portrait study 19"
      if(trial||painted19){
        // Both studies have dedicated iris geometry. The face must not follow gaze.
        const weights=doc.accessors[iris.attributes.WEIGHTS_0]
        assert.equal(weights.componentType,5126)
        assert.equal(weights.count,eyeJoints.count)
        const values=bytes(weights.bufferView)
        const counts=new Map([[eyeLSkin,0],[eyeRSkin,0]])
        for(let i=0;i<eyeJoints.count;i++){
          const joint=eyeJoints.componentType===5123?data.readUInt16LE(i*8):data[i*4]
          assert.equal(values.readFloatLE(i*16),1)
          for(let j=1;j<4;j++)assert.equal(values.readFloatLE(i*16+4*j),0)
          counts.set(joint,counts.get(joint)+1)
        }
        assert.equal(counts.get(eyeLSkin),counts.get(eyeRSkin))
        assert.ok(counts.get(eyeLSkin)>=85)
        for(const prim of headMesh.primitives){
          const joints=doc.accessors[prim.attributes.JOINTS_0]
          const stream=bytes(joints.bufferView)
          const weights=doc.accessors[prim.attributes.WEIGHTS_0]
          const values=bytes(weights.bufferView)
          assert.equal(weights.componentType,5126)
          assert.equal(weights.count,joints.count)
          for(let i=0;i<joints.count;i++){
            const j=joints.componentType===5123?stream.readUInt16LE(i*8):stream[i*4]
            assert.equal(doc.nodes[headSkin.joints[j]].name,"head")
            assert.equal(values.readFloatLE(i*16),1)
            for(let k=1;k<4;k++)assert.equal(values.readFloatLE(i*16+4*k),0)
          }
        }
      }else{
        const prim=headMesh.primitives[0]
        const jAcc=doc.accessors[prim.attributes.JOINTS_0]
        const wAcc=doc.accessors[prim.attributes.WEIGHTS_0]
        const jBytes=bytes(jAcc.bufferView),wBytes=bytes(wAcc.bufferView)
        const jArr=jAcc.componentType===5123?new Uint16Array(jBytes.buffer,jBytes.byteOffset,jAcc.count*4):new Uint8Array(jBytes.buffer,jBytes.byteOffset,jAcc.count*4)
        const wArr=new Float32Array(wBytes.buffer,wBytes.byteOffset,wAcc.count*4)
        let eyeLVerts=0,eyeRVerts=0
        for(let v=0;v<jAcc.count;v++){
          for(let k=0;k<4;k++){
            if(wArr[4*v+k]>0.01){
              if(jArr[4*v+k]===eyeLSkin)eyeLVerts++
              if(jArr[4*v+k]===eyeRSkin)eyeRVerts++
            }
          }
        }
        assert.ok(eyeLVerts>100&&eyeRVerts>100,`VRM head mesh eye weights too low: L=${eyeLVerts} R=${eyeRVerts}`)
      }
      {
        const gl=doc.animations.find(a=>a.name==="gazeLevel")
        const gp=doc.animations.find(a=>a.name==="gazePitch")
        assert.deepEqual(new Set(gl.channels.map(c=>doc.nodes[c.target.node].name)),new Set(["eye.L","eye.R"]))
        assert.ok(gl.channels.every(c=>c.target.path==="translation"),"VRM gazeLevel must use translation")
        assert.deepEqual(new Set(gp.channels.map(c=>doc.nodes[c.target.node].name)),new Set(["eye.L","eye.R"]))
        assert.ok(gp.channels.every(c=>c.target.path==="rotation"),"VRM gazePitch must use rotation")
      }
      for(const anim of doc.animations){
        const isLoop=!["jawLevel","blinkLevel","gazeLevel","gazePitch"].includes(anim.name)
        for(const {target,sampler} of anim.channels){
          if(target.path!=="rotation")continue
          const out=doc.accessors[anim.samplers[sampler].output]
          const values=bytes(out.bufferView)
          for(let i=0;i<out.count;i++){
            const q=[0,1,2,3].map(k=>values.readFloatLE(16*i+4*k))
            assert.ok(Math.abs(Math.hypot(...q)-1)<1e-4,`${anim.name} non-unit quat`)
          }
          if(isLoop){
            for(let k=0;k<4;k++){
              const first=values.readFloatLE(4*k)
              const last=values.readFloatLE(16*(out.count-1)+4*k)
              assert.ok(Math.abs(first-last)<1e-4,`${anim.name} loop discontinuity`)
            }
          }
        }
      }
      if(target==="headset"){
        for(const m of doc.materials){
          const pbr=m.pbrMetallicRoughness
          if(painted19&&["Material_hair","WhaleIris","WhaleFace"].includes(m.name)){
            assert.ok(m.extensions?.KHR_materials_unlit && pbr?.baseColorTexture,m.name)
            assert.deepEqual(pbr.baseColorFactor??[1,1,1,1],[1,1,1,1])
          }else if(pbr?.baseColorTexture){
            assert.equal(m.emissiveTexture?.index,pbr.baseColorTexture.index,m.name)
            for(let i=0;i<3;i++){
              assert.ok(pbr.baseColorFactor[i]+m.emissiveFactor[i]<=1.01,m.name)
            }
          }
          if(m.normalTexture?.extensions?.KHR_texture_transform){
            assert.fail(m.name+" must not use KHR_texture_transform on normalTexture for headset")
          }
        }
      }
      for(const cname of ["Material_upper_body","Material_lower_body"]){
        const cm=doc.materials.find(m=>m.name===cname)
        assert.ok(cm?.normalTexture,`${cname} missing normalTexture`)
        assert.ok(cm?.pbrMetallicRoughness?.metallicRoughnessTexture,`${cname} missing metallicRoughnessTexture`)
      }
      const byName = name => doc.materials.find(m=>m.name===name)
      const shadow = doc.meshes.find(m=>m.name==="ContactShadow").primitives[0]
      assert.equal(doc.materials[shadow.material].alphaMode,"BLEND")
      assert.ok(doc.accessors[shadow.attributes.POSITION].min[1]>=0)
      assert.ok(doc.accessors[shadow.attributes.COLOR_0].normalized)
      assert.ok(doc.samplers.every(s=>s.minFilter===9987))
      const hairFinish=byName("Material_hair").extensions
      if(painted19)assert.ok(hairFinish.KHR_materials_unlit)
      else assert.ok(hairFinish.KHR_materials_anisotropy.anisotropyStrength>0)
      for(const name of ["Material_head.001","WhaleStockingsBriefs"]){
        const finish=byName(name).pbrMetallicRoughness.metallicRoughnessTexture.index
        assert.equal(doc.images[doc.textures[finish].source].mimeType,"image/png")
      }
      const skirt=doc.nodes.find(n=>n.name==="Spring_59_skirt")
      const attrs=doc.meshes[skirt.mesh].primitives[0].attributes
      assert.equal(doc.accessors[attrs.COLOR_0].count,doc.accessors[attrs.POSITION].count)
      console.log(role+" (VRM)",target,{triangles:triTotal,meshes:doc.meshes.length,clips:names.length,materials:doc.materials.length,morphs:headMesh.extras.targetNames.length})
      continue
    }
    const prims=doc.meshes[0].primitives
    const prim=prims[0],attr=prim.attributes
    assert.equal(prims.length,role==="whale"?5:1)
    for(const p of prims){
      assert.deepEqual(p.attributes,attr)
    }
    function bytes(i){
      const v=doc.bufferViews[i],start=end+8+(v.byteOffset||0)
      assert.ok(start+v.byteLength<=b.length)
      return b.subarray(start,start+v.byteLength)
    }
    const map=hash(bytes(doc.images[0].bufferView))
    const names=(doc.animations||[]).map(a=>a.name)
    texture??=map
    clips??=names
    assert.equal(map,texture)
    assert.deepEqual(names,clips)
    const pos=doc.accessors[attr.POSITION]
    let triTotal=0
    for(const p of prims){
      const idx=doc.accessors[p.indices]
      assert.equal(idx.componentType,5125)
      assert.ok(idx.count%3===0)
      const data=bytes(idx.bufferView)
      let max=0
      for(let i=0;i<idx.count;i++)max=Math.max(max,data.readUInt32LE(4*i))
      assert.equal(max,idx.max[0])
      assert.ok(max<pos.count)
      triTotal+=idx.count/3
    }
    if(role==="dragon")assert.ok(triTotal<=(target==="headset"?120000:320000))
    const xyz=bytes(pos.bufferView),normals=bytes(doc.accessors[attr.NORMAL].bufferView)
    let face=0
    for(let i=0;i<pos.count;i++){
      const p=i*12,x=xyz.readFloatLE(p),y=xyz.readFloatLE(p+4),z=xyz.readFloatLE(p+8)
      assert.ok(Number.isFinite(x+y+z))
      if(Math.abs(x+(role==="whale" ? .026 : 0))<.06&&y>.806&&y<.899&&z>.055)face++
      assert.ok(Math.abs(Math.hypot(normals.readFloatLE(p),normals.readFloatLE(p+4),normals.readFloatLE(p+8))-1)<.005)
    }
    assert.equal(names.length,role==="whale"?37:36)
    {
      const skin=doc.skins[doc.nodes[0].skin]
      const bones=skin.joints.map(i=>doc.nodes[i].name)
      assert.equal(bones.length,role==="whale"?65:17)
      const pupils=["pupilL","pupilR"]
      const head=doc.nodes[skin.joints[bones.indexOf("Head")]]
      for(const name of pupils)assert.ok(head.children.includes(skin.joints[bones.indexOf(name)]))
      const joints=bytes(doc.accessors[attr.JOINTS_0].bufferView)
      const weights=bytes(doc.accessors[attr.WEIGHTS_0].bufferView)
      const mass=new Float64Array(bones.length)
      const seams=new Map()
      for(let i=0;i<pos.count;i++){
        let sum=0
        for(let j=4*i;j<4*i+4;j++){
          const id=joints.readUInt16LE(j*2),w=weights.readFloatLE(j*4)
          assert.ok(id<bones.length&&w>=0&&w<=1)
          if(w>0&&pupils.includes(bones[id])){
            assert.equal(bones[joints.readUInt16LE(i*8)],"Head")
            const y=xyz.readFloatLE(12*i+4)
            assert.ok(y>.849 && y<.874)
          }
          mass[id]+=w
          sum+=w
        }
        assert.ok(Math.abs(sum-1)<1e-5)
        const key=xyz.toString("hex",12*i,12*i+12)
        const prev=seams.get(key)
        if(prev!==undefined){
          assert.ok(joints.subarray(8*prev,8*prev+8).equals(joints.subarray(8*i,8*i+8)))
          assert.ok(weights.subarray(16*prev,16*prev+16).equals(weights.subarray(16*i,16*i+16)))
        }
        seams.set(key,i)
      }
      bones.forEach((name,i)=>assert.ok(name==="LipWidth"||mass[i]>1,"unbound "+name))
      for(const anim of doc.animations){
        const jaw=anim.name==="jawLevel"
        const blink=anim.name==="blinkLevel"
        const gaze=["gazeLevel","gazePitch"].includes(anim.name)
        if(gaze)assert.deepEqual(anim.channels.map(c=>doc.nodes[c.target.node].name),pupils)
        if(blink)assert.deepEqual(anim.channels.map(c=>doc.nodes[c.target.node].name),["EyelidL","EyelidR"])
        assert.equal(anim.channels.length,gaze?2:blink?2:role==="dragon"?(jaw?1:15):jaw?5:61)
        if(role==="whale"&&!jaw&&!blink&&!gaze){
          const tracked=new Set(anim.channels.map(c=>doc.nodes[c.target.node].name))
          for(const side of ["Left","Right"]){
            for(const finger of ["Thumb","Index","Middle","Ring","Pinky"]){
              const base=side+finger,tip=base+"Tip"
              assert.ok(tracked.has(base)&&tracked.has(tip),anim.name+" missing "+base)
              const node=doc.nodes[skin.joints[bones.indexOf(base)]]
              assert.ok(node.children.includes(skin.joints[bones.indexOf(tip)]))
              if(finger!=="Thumb"){
                const distal=base+"Distal"
                assert.ok(tracked.has(distal),anim.name+" missing "+distal)
                assert.ok(doc.nodes[skin.joints[bones.indexOf(tip)]].children.includes(skin.joints[bones.indexOf(distal)]))
              }
            }
          }
        }
        if(role==="whale"&&anim.name==="idle"){
          const targets=new Map(anim.channels.map(c=>[doc.nodes[c.target.node].name,c.target.path]))
          assert.equal(targets.get("Root"),"translation")
          for(const b of ["Spine","Chest","BackHairL","BackHairR","LeftIndex","RightIndex","LeftThigh","LeftShin","LeftFoot","RightThigh","RightShin","RightFoot"]){
            assert.equal(targets.get(b),"rotation","idle missing rest track for "+b)
          }
        }
        for(const {target,sampler} of anim.channels){
          if(jaw)assert.ok((role==="whale"?["LipWidth","UpperLip","LowerLip","LeftCorner","RightCorner"]:["Lip"]).includes(doc.nodes[target.node].name))
          if(blink)assert.equal(target.path,"scale")
          if(gaze)assert.equal(target.path,anim.name==="gazeLevel"?"translation":"rotation")
          const out=doc.accessors[anim.samplers[sampler].output]
          const values=bytes(out.bufferView),width=target.path==="rotation"?4:3
          for(let j=0;j<width;j++){
            const first=values.readFloatLE(4*j),last=values.readFloatLE(4*((out.count-1)*width+j))
            if(gaze){
              const neutral=values.readFloatLE(4*(Math.floor(out.count/2)*width+j))
              const bind=target.path==="rotation"?[0,0,0,1]:doc.nodes[target.node].translation
              assert.ok(Math.abs(neutral-bind[j])<1e-6)
              if(j===0)assert.ok(Math.abs(last-first)>.001)
            }else if(blink){
              if(j===1)assert.ok(last>first,"blinkLevel must open->close on Y scale")
            }else if(!jaw)assert.ok(Math.abs(first-last)<1e-5,anim.name+" discontinuity")
            else if(j===(doc.nodes[target.node].name==="LipWidth"?0:1))assert.ok(last>first)
          }
        }
      }
    }
    if(role==="whale"){
      assert.equal(doc.materials[prims[4].material].name,"WhaleHand")
      assert.ok(doc.accessors[prims[4].indices].count/3 >= (target==="headset"?4300:11000))
      const cloth=doc.materials[prims[1].material]
      assert.equal(cloth.name,"WhaleCloth")
      assert.equal(cloth.doubleSided,true)
      assert.equal(cloth.pbrMetallicRoughness.roughnessFactor,1)
      assert.equal(cloth.pbrMetallicRoughness.metallicFactor,0)
      if(target==="desktop"){
        assert.ok(cloth.normalTexture?.extensions?.KHR_texture_transform)
        assert.ok(cloth.extensions?.KHR_materials_sheen)
        assert.ok(doc.extensionsUsed?.includes("KHR_materials_sheen"))
        assert.ok(doc.extensionsUsed?.includes("KHR_texture_transform"))
      }
      const stock=doc.materials[prims[2].material]
      assert.equal(stock.name,"WhaleStocking")
      assert.equal(stock.pbrMetallicRoughness.metallicFactor,0)
      assert.ok(stock.pbrMetallicRoughness.roughnessFactor>.6&&stock.pbrMetallicRoughness.roughnessFactor<=1)
      if(target==="desktop")assert.ok(stock.extensions?.KHR_materials_sheen)
      const lid=doc.materials[prims[3].material]
      assert.equal(lid.name,"WhaleEyelid")
      assert.equal(lid.doubleSided,true)
      assert.equal(lid.pbrMetallicRoughness.metallicFactor,0)
      assert.equal(lid.pbrMetallicRoughness.roughnessFactor,1)
    }
    if(target==="headset"){
      // Fixed sampling boxes for the two pinned source models.
      assert.ok(face>=(role==="whale" ? 4400 : 3600),role+" facial detail regression")
      for(const p of prims){
        const m=doc.materials[p.material],pbr=m.pbrMetallicRoughness
        assert.equal(m.emissiveTexture.index,pbr.baseColorTexture.index)
        assert.ok(m.emissiveFactor.every((v,i)=>Math.abs(v+pbr.baseColorFactor[i]-1)<1e-6))
      }
      if(role==="dragon"){
        const color=doc.accessors[attr.COLOR_0]
        assert.equal(color.count,pos.count)
        assert.equal(color.type,"VEC4")
        assert.equal(color.componentType,5121)
        assert.equal(color.normalized,true)
        const rgba=bytes(color.bufferView)
        assert.equal(rgba.length,pos.count*4)
        let shaded=0,lit=0
        for(let i=0;i<rgba.length;i+=4){
          assert.ok(rgba[i]===rgba[i+1]&&rgba[i]===rgba[i+2]&&rgba[i+3]===255)
          if(rgba[i]<180)shaded++
          if(rgba[i]>240)lit++
        }
        assert.ok(shaded>1000&&lit>1000,"missing light or shade")
      }
    }
    console.log(role,target,{triangles:triTotal,faceVertices:face,clips:names.length,materials:doc.materials.length})
  }
}
