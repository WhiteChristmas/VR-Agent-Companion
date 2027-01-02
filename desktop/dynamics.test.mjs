import test from "node:test"
import assert from "node:assert/strict"
import { Bone, Vector3 } from "three"
import { SecondaryPoint, WhaleDynamics } from "./dynamics.mjs"

function makeBone(name, pos = [0, 1, 0]) {
  return { name, position: new Vector3(...pos) }
}

test("world-space hair lag is applied once, even when the tip is listed first", () => {
  const root=new Bone(), hips=new Bone(), mid=new Bone(), tip=new Bone()
  root.add(hips)
  hips.add(mid)
  mid.position.y=1
  mid.add(tip)
  tip.position.y=-.14
  const sim=new WhaleDynamics(new Map([
    ["hips",hips],["DS_hair_01_1_03",tip],["DS_hair_01_1_02",mid]
  ]))
  sim.step(1/30,"sitSeiza")
  sim.restore()
  hips.position.x=.18
  sim.step(1/30,"sitSeiza")
  const delivered=tip.getWorldPosition(new Vector3()).sub(new Vector3(.18,.86,0))
  const point=sim.pointByName.get("DS_hair_01_1_03")
  assert.ok(delivered.distanceTo(point.lastOffset)<1e-6)
  assert.ok(Math.abs(delivered.length()-.025)<1e-5)
})

test("rapid lift followed by release agrees across frame rates, teleports still reset", () => {
  for(const layer of ["mid","tip","cloth"]){
    const rebound=[]
    for(const fps of [30,60,72,90,120]){
      const p=new SecondaryPoint(makeBone("spring"),layer!=="cloth",{layer})
      const anchor=new Vector3(0,1,0)
      p.step(anchor,1/fps,[])
      for(let i=1;i<=fps;i++){
        anchor.x=.18*Math.min(1,i*30/fps)
        const delta=p.step(anchor,1/fps,[])
        if(i===Math.ceil(fps/30))assert.ok(delta.x < -.012)
        if(i===fps/6)rebound.push(delta.x)
      }
      assert.ok(Math.abs(p.lastOffset.x)<.0001)
      assert.equal(p.step(new Vector3(1,1,0),1/fps,[]).length(),0)
    }
    assert.ok(Math.max(...rebound)-Math.min(...rebound)<.0005)
  }
})

test("a sliding pleat reserves capsule clearance before limiting travel", () => {
  const p=new SecondaryPoint(makeBone("pleat"),false)
  const leg={start:new Vector3(),axis:new Vector3(0,2,0),radius:.07}
  p.step(new Vector3(.11,1.014,0),1/120,[])
  const delta=p.step(new Vector3(.11,1,0),1/120,[leg])
  assert.ok(Math.abs(delta.x-.01)<.0001)
  assert.ok(delta.y>.009&&delta.length()<=.014001)
})

test("an obstructed tip can use the mid joint's outward motion to clear a shoulder", () => {
  const mid=new SecondaryPoint(makeBone("mid"),true,{layer:"mid",gravityY:0})
  const tip=new SecondaryPoint(makeBone("tip"),true,{gravityY:0})
  tip.parentPoint=mid
  const shoulder={start:new Vector3(),axis:new Vector3(0,2,0),radius:.07}
  mid.step(new Vector3(.063,1,0),1/60,[shoulder])
  const delta=tip.step(new Vector3(.045,.9,0),1/60,[shoulder])
  assert.ok(Math.abs(delta.x-.033)<1e-5)
  assert.ok(delta.distanceTo(mid.lastOffset)<=.025001)
})

test("full-body obstacles follow both sides and tolerate a missing toe joint", () => {
  const bones = new Map()
  for (const name of ["hips","spine","chest","neck","head"]) bones.set(name,makeBone(name))
  for (const side of ["L","R"]) {
    for (const base of ["shoulder","upper_arm","lower_arm","hand","middle_proximal","upper_leg","lower_leg","foot","toes"]) {
      const name = base + "." + side
      bones.set(name,makeBone(name))
    }
  }
  const {segments} = new WhaleDynamics(bones)
  assert.equal(segments.length,20)
  assert.equal(segments.filter(s => s.torso).length,4)
  for (const side of [".L",".R"]) {
    const shoe = segments.find(s => s.b.name === "toes"+side)
    assert.equal(shoe.a.name,"foot"+side)
    assert.ok(segments.some(s => s.a.name === "hips" && s.b.name === "upper_leg"+side))
    shoe.axis.set(0,0,.13)
    for (const fps of [30,60,90,120]) {
      const cloth = new SecondaryPoint(makeBone("DS_skirt_1_02"),false)
      const offset = cloth.step(new Vector3(0,0,.213),1/fps,[shoe])
      assert.ok(Math.abs(offset.z-.008)<.0001)
    }
  }
  bones.delete("toes.L")
  assert.equal(new WhaleDynamics(bones).segments.length,19)
})

test("layered hair tip deflects further and settles slower than mid strand", () => {
  const mid = new SecondaryPoint(makeBone("DS_hair_01_1_02"), true, { layer: "mid" })
  const tip = new SecondaryPoint(makeBone("DS_hair_01_1_03"), true, { layer: "tip" })
  const anchor0 = new Vector3(0, 1.2, 0)
  const anchor1 = new Vector3(0.06, 1.2, 0)
  mid.step(anchor0, 1 / 60, [])
  tip.step(anchor0, 1 / 60, [])

  let midMax = 0, tipMax = 0
  for (let i = 0; i < 12; i++) {
    midMax = Math.max(midMax, mid.step(anchor1, 1 / 60, []).length())
    tipMax = Math.max(tipMax, tip.step(anchor1, 1 / 60, []).length())
  }
  assert.ok(tipMax > midMax * 1.15, `expected tipMax (${tipMax.toFixed(4)}) > midMax * 1.15 (${(midMax * 1.15).toFixed(4)})`)
})

test("cloth neighbor-pleat coupling propagates deflection and respects arc length", () => {
  const pleat = new SecondaryPoint(makeBone("DS_skirtFold_L_Lower"), false, { layer: "cloth" })
  const anchor = new Vector3(0.15, 0.5, 0.2)
  const parent = new Vector3(0.15, 0.6, 0.2)
  const neighborPull = new Vector3(0.02, 0, 0.01)
  pleat.step(anchor, 1 / 60, [], null, parent, 0.1)

  let disp
  for (let i = 0; i < 10; i++) {
    disp = pleat.step(anchor, 1 / 60, [], neighborPull, parent, 0.1)
  }
  assert.ok(disp.x > 0.002, `expected neighbor pull to deflect pleat (+X), got ${disp.x}`)
  const worldPos = anchor.clone().add(disp)
  assert.ok(worldPos.distanceTo(parent) <= 0.105, "arc constraint exceeded")

  // Stability check across frame rates & NaN
  for (const fps of [30, 60, 90, 120]) {
    const pt = new SecondaryPoint(makeBone("DS_skirt_1_02"), false, { layer: "cloth" })
    const out = pt.step(anchor, 1 / fps, [], null, parent, 0.1)
    assert.ok(Number.isFinite(out.x) && Number.isFinite(out.y) && Number.isFinite(out.z))
    const bad = pt.step(anchor, NaN, [], null, parent, 0.1)
    assert.equal(bad.length(), 0)
  }
})

test("pinch limits just two springs, including while a greeting fades out", () => {
  const make=()=>{
    const root=new Bone(),hips=new Bone()
    root.add(hips)
    const bones=new Map([["hips",hips]])
    for(const n of [1,5,6]){
      const joint=new Bone()
      joint.position.set(.01*n,.7,.04)
      hips.add(joint)
      bones.set("DS_skirt_"+n+"_02",joint)
    }
    return new WhaleDynamics(bones)
  }
  const reference=make(),pinned=make()
  for(const [clip,weight,travel] of [
    ["tailGreeting",0,1],["tailGreeting",.01,1],["tailGreeting",.20,.55],
    ["tailGreeting",.39,.1],["tailGreeting",1,.1],["wave",.5,.1],["wave",.2,.55],["wave",0,1],["wave",NaN,1],
  ]){
    reference.restore()
    pinned.restore()
    reference.step(1/60,clip)
    pinned.step(1/60,clip,weight)
    for(const [name,p] of pinned.pointByName){
      const other=reference.pointByName.get(name)
      const free=other.bone.position.distanceTo(other.bind)
      assert.ok(free>0)
      const ratio=p.bone.position.distanceTo(p.bind)/free
      assert.ok(Math.abs(ratio-(name==="DS_skirt_1_02"?1:travel))<1e-7)
    }
  }
})
