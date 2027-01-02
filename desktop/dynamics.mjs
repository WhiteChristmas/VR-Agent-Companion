// Layered hair inertia/damping (16 springs), coupled cloth pleats (7 springs),
// and torso+limb capsule collision (20 capsules) in bind-pose metres (V19).
// Run after authored clips, gaze and cloth input.
import {Vector3, Quaternion} from "three"

const smooth=/^(spine|chest|neck|(?:shoulder|upper_arm|lower_arm|hand)\.[LR])$/
const hairMid=/^DS_hair_(01_[123]|31_1|51_1|56_1|40_[12])_02$/
const hairTip=/^DS_hair_(01_[123]|31_1|51_1|56_1|40_[12])_03$/
const cloth=/^DS_skirt(?:Fold_(C_LowerL|[LR]_Lower)|_[1568]_02)$/

const PLEAT_NEIGHBORS = {
  DS_skirtFold_C_LowerL: ["DS_skirtFold_L_Lower", "DS_skirtFold_R_Lower"],
  DS_skirtFold_L_Lower:  ["DS_skirtFold_C_LowerL", "DS_skirt_1_02", "DS_skirt_5_02"],
  DS_skirtFold_R_Lower:  ["DS_skirtFold_C_LowerL", "DS_skirt_6_02", "DS_skirt_8_02"],
  DS_skirt_1_02:         ["DS_skirtFold_L_Lower", "DS_skirt_5_02"],
  DS_skirt_5_02:         ["DS_skirtFold_L_Lower", "DS_skirt_1_02"],
  DS_skirt_6_02:         ["DS_skirtFold_R_Lower", "DS_skirt_8_02"],
  DS_skirt_8_02:         ["DS_skirtFold_R_Lower", "DS_skirt_6_02"],
}

class Turn {
  constructor(bone){
    this.bone=bone
    this.speed=new Vector3()
    this.age=1
  }
  step(dt,changed){
    const q=this.bone.quaternion
    if(!this.previous||!(dt>=.0001&&dt<=.1)){
      this.previous=q.clone()
      this.speed.setScalar(0)
      this.age=1
      return
    }
    if(changed){
      const old=q.clone().invert().multiply(this.previous)
      this.residual=new Vector3(old.x,old.y,old.z).multiplyScalar(old.w<0?-1:1)
      this.carry=this.speed.clone().clampLength(0,2.5)
      this.age=0
    }
    this.age+=dt
    if(this.age<.32){
      this.input=q.clone()
      const d=this.residual.clone().multiplyScalar(1+26*this.age).addScaledVector(this.carry,this.age)
        .multiplyScalar(Math.exp(-26*this.age)).clampLength(0,.9999)
      q.multiply(new Quaternion(d.x,d.y,d.z,Math.sqrt(1-d.lengthSq())))
    }
    const delta=this.previous.invert().multiply(q)
    this.speed.set(delta.x,delta.y,delta.z).multiplyScalar((delta.w<0?-1:1)/dt)
    this.previous.copy(q)
  }
}

function capsuleDelta(out,point,start,axis){
  out.subVectors(point,start)
  return out.addScaledVector(axis,-Math.max(0,Math.min(1,out.dot(axis)/Math.max(axis.lengthSq(),1e-9))))
}

export class SecondaryPoint{
  constructor(bone,isHair,{layer=isHair?"tip":"cloth",stiffness,damping,cap,gravityY}={}){
    this.bone=bone
    this.name=bone?.name??""
    this.bind=bone?.position?.clone()??new Vector3()
    this.hair=isHair
    this.layer=layer
    this.stiffness=stiffness??(isHair?(layer==="mid"?340:205):350)
    this.damping=damping??(isHair?(layer==="mid"?25:17):22)
    this.cap=cap??(isHair?(layer==="mid"?.013:.025):.014)
    this.gravityY=gravityY??(isHair?(layer==="mid"?-.002:-.004):-.0018)
    this.velocity=new Vector3()
    this.lastOffset=new Vector3()
    this.contacts=0
  }
  step(anchor,dt,segments,neighborDelta=null,parentAnchor=null,restLen=0){
    const p=this.position??=anchor.clone(),v=this.velocity
    // The interrupted sit can travel more than 15 cm per frame at 30 Hz.
    // Measure the animated anchor alone, excluding last frame's spring lag.
    const from=new Vector3().subVectors(p,this.lastOffset)
    if(!(dt>=.0001&&dt<=.1)||from.distanceToSquared(anchor)>Math.max(.15,7*dt)**2){
      this.previousParent=null
      p.copy(anchor)
      v.setScalar(0)
      this.lastOffset.setScalar(0)
      return new Vector3()
    }
    // Only apply gentle gravity sag while elevated above floor plane (protects sitSeiza hem gap).
    const grav=anchor.y>.08?this.gravityY:0
    // Follow the moving anchor through each substep. Feeding the end pose to
    // the entire frame stores excess velocity on release at low frame rates.
    const count=Math.ceil(dt*120),h=dt/count
    const d=new Vector3(),target=new Vector3()
    const arc=!this.hair&&parentAnchor&&restLen>1e-4
    const parent=arc?new Vector3():null
    for(let i=1;i<=count;i++){
      target.lerpVectors(from,anchor,i/count)
      d.subVectors(target,p).clampLength(0,this.cap)
      d.y+=grav
      v.multiplyScalar(Math.max(0,1-this.damping*h)).addScaledVector(d,h*this.stiffness)
      if(neighborDelta)v.addScaledVector(neighborDelta,h*(.28*this.stiffness+48))
      p.addScaledVector(v,h)
      if(arc){
        parent.lerpVectors(this.previousParent??parentAnchor,parentAnchor,i/count)
        p.sub(parent).clampLength(0,restLen*1.02).add(parent)
      }
      p.sub(target).clampLength(0,this.cap).add(target)
    }
    this.previousParent=parent
    let origin=anchor
    for(const {start,axis,radius:limb,torso} of segments){
      // Torso capsules guide hair away from the chest/back without pushing seated skirt folds.
      if(torso&&!this.hair)continue
      const radius=limb+(this.hair ? (this.layer==="mid"?.006:.008) : .05)
      capsuleDelta(d,p,start,axis)
      const n=d.length()
      if(n>=radius)continue
      this.contacts++
      if(n<1e-5)d.set(0,0,this.hair?-1:1)
      else d.divideScalar(n)
      p.addScaledVector(d,radius-n)
      // A radial clamp after collision can pull the point straight back into
      // the limb. Reserve normal clearance first, then keep tangential motion.
      if(p.distanceToSquared(origin)>this.cap*this.cap){
        let distance=capsuleDelta(target,origin,start,axis).length()
        // Only a direct contact may borrow the parent's outward displacement.
        // Free motion is independent, so the two springs never double the lag.
        if(origin===anchor&&this.parentPoint&&radius-distance>this.cap&&target.dot(this.parentPoint.lastOffset)>0){
          origin=anchor.clone().add(this.parentPoint.lastOffset)
          distance=capsuleDelta(target,origin,start,axis).length()
        }
        if(distance>1e-5)d.copy(target).divideScalar(distance)
        const push=Math.min(this.cap,radius-distance)
        p.sub(origin).addScaledVector(d,-p.dot(d))
          .clampLength(0,Math.sqrt(Math.max(0,this.cap*this.cap-push*push)))
          .addScaledVector(d,push).add(origin)
      }
      v.addScaledVector(d,-1.12*Math.min(0,v.dot(d)))
    }
    p.sub(origin).clampLength(0,this.cap).add(origin)
    d.subVectors(p,anchor)
    this.lastOffset.copy(d)
    return d
  }
}

export class WhaleDynamics{
  constructor(bones){
    this.turns=[]
    this.points=[]
    this.pointByName=new Map()
    this.segments=[]
    this.root=bones.get("hips")?.parent
    for(const [name,bone] of bones){
      if(smooth.test(name))this.turns.push(new Turn(bone))
      let pt=null
      if(hairMid.test(name))pt=new SecondaryPoint(bone,true,{layer:"mid"})
      else if(hairTip.test(name))pt=new SecondaryPoint(bone,true,{layer:"tip"})
      else if(cloth.test(name))pt=new SecondaryPoint(bone,false,{layer:"cloth"})
      if(pt){
        pt.name=name
        pt.restLen=bone.position.length()
        this.points.push(pt)
        this.pointByName.set(name,pt)
      }
    }
    const byBone=new Map(this.points.map(p=>[p.bone,p]))
    for(const p of this.points)p.parentPoint=byBone.get(p.bone.parent)
    this.points.sort((a,b)=>Number(!!a.parentPoint)-Number(!!b.parentPoint))
    for(const [from,to,radius] of [["hips","spine",.090],["neck","head",.042],["spine","chest",.095],["chest","neck",.075]]){
      const a=bones.get(from),b=bones.get(to)
      if(a&&b)this.segments.push({a,b,radius,torso:true,start:new Vector3(),axis:new Vector3()})
    }
    for(const side of [".L",".R"]){
      for(const [from,to,radius] of [["shoulder","upper_arm",.048],["hips","upper_leg",.073],
        ["foot","toes",.041],["upper_arm","lower_arm",.075],["lower_arm","hand",.065],
        ["hand","middle_proximal",.059],["upper_leg","lower_leg",.092],["lower_leg","foot",.067]]){
        const a=bones.get(from==="hips"?from:from+side),b=bones.get(to+side)
        if(a&&b)this.segments.push({a,b,radius,torso:false,start:new Vector3(),axis:new Vector3()})
      }
    }
  }
  restore(){
    for(const t of this.turns)if(t.input){
      t.bone.quaternion.copy(t.input)
      t.input=null
    }
    for(const p of this.points)p.bone.position.copy(p.bind)
  }
  step(dt,clip,greetingFold=0){
    if(!this.root)return
    for(const t of this.turns)t.step(dt,this.clip!=null&&this.clip!==clip)
    this.clip=clip
    this.root.updateWorldMatrix(true,true)
    const inv=this.root.matrixWorld.clone().invert()
    for(const s of this.segments){
      s.start.setFromMatrixPosition(s.a.matrixWorld).applyMatrix4(inv)
      s.axis.setFromMatrixPosition(s.b.matrixWorld).applyMatrix4(inv).sub(s.start)
    }
    // Snapshot previous frame pleat offsets for symmetric ring force propagation.
    const prevCloth=new Map()
    for(const p of this.points)if(!p.hair)prevCloth.set(p.name,p.lastOffset.clone())
    const parentPos=new Vector3()
    for(const p of this.points){
      const anchor=new Vector3().setFromMatrixPosition(p.bone.matrixWorld).applyMatrix4(inv)
      let nbDelta=null,pAnc=null
      if(!p.hair){
        const nbs=PLEAT_NEIGHBORS[p.name]
        if(nbs){
          nbDelta=new Vector3()
          let n=0
          for(const nm of nbs){const d=prevCloth.get(nm);if(d){nbDelta.add(d);n++}}
          if(n>0)nbDelta.divideScalar(n)
          else nbDelta=null
        }
        pAnc=parentPos.setFromMatrixPosition(p.bone.parent.matrixWorld).applyMatrix4(inv)
      }
      p.step(anchor,dt,this.segments,nbDelta,pAnc,p.restLen)
    }
    // Solve all points before publishing, so even an unordered rig uses the
    // current parent offset. A strand tip already inherits its mid joint.
    for(const p of this.points){
      const local=p.bone.parent.matrixWorld.clone().invert().multiply(this.root.matrixWorld)
      p.bone.position.copy(p.position)
      if(p.parentPoint)p.bone.position.sub(p.parentPoint.lastOffset)
      p.bone.position.applyMatrix4(local)
      // Only the two springs carrying the pinched fabric are constrained.
      // Hold early enough for the fingertips on approach. Velocity and
      // collisions continue to solve so release remains continuous.
      if((p.name==="DS_skirt_5_02"||p.name==="DS_skirt_6_02")&&Number.isFinite(greetingFold)&&greetingFold>.01){
        const t=Math.min(1,(greetingFold-.01)/.38)
        p.bone.position.lerp(p.bind,.9*t*t*(3-2*t))
      }
    }
  }
}
