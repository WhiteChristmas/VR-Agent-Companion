// Check the delivered greeting in the same mixer used by the desktop preview.
import assert from "node:assert/strict"
import {AnimationMixer,LoopOnce,Quaternion,Vector3} from "../desktop/node_modules/three/build/three.module.js"
import {loadPlayback} from "./whale_playback.mjs"

const {scene,animations,json}=await loadPlayback(process.argv[2])
const {remaster,greetingStep,greetingTurn}=json.asset.extras
const staggered=Number(remaster.split(" ").at(-1))>=55
assert.deepEqual(greetingStep,staggered?[40,128,0]:[47,46,0])
if(staggered)assert.equal(greetingTurn,10)
const clip=animations.find(c=>c.name==="tailGreeting")
const mixer=new AnimationMixer(scene)
const action=mixer.clipAction(clip).setLoop(LoopOnce,1).play()
action.clampWhenFinished=true
action.paused=true
function pose(t){
  action.time=t*clip.duration
  mixer.update(0)
  return ["footL","footR","hips"].map(name=>
    scene.getObjectByName(name).getWorldPosition(new Vector3()).multiplyScalar(1000))
}
const [support,moving,hips]=pose(0)
// Blender XYZ to glTF X, Z, -Y. Only the right foot moves.
const landed=moving.clone().add(new Vector3(greetingStep[0],0,-greetingStep[1]))
const shifted=hips.clone().add(staggered?new Vector3(40,-28,4):new Vector3(41,-12,4))
const yaw=()=>scene.getObjectByName("footR").getWorldQuaternion(new Quaternion())
const bind=yaw()
const turned=new Quaternion().setFromAxisAngle(new Vector3(0,1,0),Math.PI/18).multiply(bind)
for(const hz of [30,72]){
  let peak=0,slip=0,lifts=0,up=false
  const end=clip.duration*hz
  for(let i=0;i<=Math.ceil(end);i++){
    const t=Math.min(i/end,1), phase=Math.min(t,1-t)
    const [left,right,center]=pose(t)
    const rise=right.y-moving.y
    assert.ok(rise>-.2,`Foot dips below rest at ${hz} Hz frame ${i}`)
    peak=Math.max(peak,rise)
    if(!up&&rise>1)lifts++
    up=rise>1
    slip=Math.max(slip,left.distanceTo(support))
    if(phase<.08)slip=Math.max(slip,right.distanceTo(moving))
    if(staggered && (phase<.08 || phase>.34)){
      assert.ok(yaw().angleTo(phase>.34 ? turned : bind)<.001,"Foot turns while planted")
    }
    if(phase>.34){
      slip=Math.max(slip,right.distanceTo(landed))
      assert.ok(center.distanceTo(shifted)<.25,"Missing weight transfer")
    }
  }
  assert.equal(lifts,2,"Expected a step in and a step back")
  assert.ok(peak>20&&peak<26,"Unexpected ankle lift")
  assert.ok(slip<.25,"Planted ankle moved")
  assert.ok(pose(1)[2].distanceTo(hips)<.01,"Greeting did not return to rest")
  console.log({hz,lifts,peakMm:peak,plantedAnkleSlipMm:slip})
}
