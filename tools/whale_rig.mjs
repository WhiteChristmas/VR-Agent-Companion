// Skeleton calibrated to the supplied front view. Coordinates are normalized by standing height.
export function rigWhale(doc, xyz, indices, add){
  const nodes=doc.nodes, bones=[], inverse=[]
  function bone(name,parent,x,y,z){
    const index=bones.length, pivot=[x,y,z]
    const translation=pivot.map((v,i)=>v-(bones[parent]?.pivot[i]??0))
    const node=nodes.push({name,translation})-1
    if(parent!==null)(nodes[bones[parent].node].children??=[]).push(node)
    bones.push({pivot,node})
    inverse.push(1,0,0,0,0,1,0,0,0,0,1,0,-x,-y,-z,1)
    return index
  }
  const root=bone("Root",null,-.026,.43,.04)
  const chest=bone("Chest",root,-.026,.55,.04)
  const head=bone("Head",chest,-.026,.78,.04)
  const tail=bone("Fluke",root,.05,.39,-.13)
  const left=bone("LeftSleeve",chest,-.11,.715,.05)
  const right=bone("RightSleeve",chest,.056,.715,.05)
  const jaw=bone("Lip",head,-.027,.831,.09)
  const count=xyz.length/3,joints=new Uint16Array(count*4),weights=new Float32Array(count*4)
  const ramp=(a,b,v)=>{const t=Math.min(1,Math.max(0,(v-a)/(b-a)));return t*t*(3-2*t)}
  // Follow connected surfaces below the elbow. Spatial thresholds alone pull
  // fingers towards the skirt and stretch the cuff across unrelated triangles.
  const parents=Uint32Array.from({length:count},(_,i)=>i)
  const seen=new Map()
  const find=i=>parents[i]===i?i:(parents[i]=find(parents[i]))
  const join=(a,b)=>{parents[find(a)]=find(b)}
  for(let i=0;i<count;i++){
    const key=xyz.subarray(3*i,3*i+3).join(",")
    if(seen.has(key))join(i,seen.get(key))
    seen.set(key,i)
  }
  for(let k=0;k<indices.length;k+=3){
    const a=indices[k],b=indices[k+1],c=indices[k+2]
    if(Math.max(xyz[3*a+1],xyz[3*b+1],xyz[3*c+1])<.625){join(a,b);join(b,c)}
  }
  const sleeves=new Set()
  for(let i=0;i<count;i++){
    const u=Math.abs(xyz[3*i]+.026),y=xyz[3*i+1],z=xyz[3*i+2]
    if(y>.46&&y<.55&&u>.176&&z>.023)sleeves.add(find(i))
  }
  for(let i=0;i<count;i++){
    const x=xyz[3*i], y=xyz[3*i+1], z=xyz[3*i+2], u=Math.abs(x+.026)
    const fluke=ramp(.38,.46,y)*ramp(.06,.145,x)*ramp(-.045,-.1,z)*ramp(.6,.51,y)
    const upper=ramp(.05+.29*(.70-y),.079+.29*(.70-y),u)*ramp(.013,.035,z)*ramp(.75,.665,y)
    const blend=ramp(.565,.617,y)
    const arm=blend*upper+(1-blend)*Number(sleeves.has(find(i)))
    const neck=ramp(.753,.807,y)
    const lip=ramp(.023,.011,u)*ramp(.018,.006,Math.abs(y-.831))*ramp(.064,.086,z)
    const torso=ramp(.34,.57,y)
    if(fluke>0){
      joints.set([tail,chest,root,0],4*i)
      weights.set([fluke,(1-fluke)*torso,(1-fluke)*(1-torso),0],4*i)
    }else if(neck>0){
      joints.set([head,chest,jaw,0],4*i)
      weights.set([neck*(1-lip),1-neck,neck*lip,0],4*i)
    }else{
      joints.set([x<-.026?left:right,chest,root,0],4*i)
      weights.set([arm,(1-arm)*torso,(1-arm)*(1-torso),0],4*i)
    }
  }
  const attr=doc.meshes[0].primitives[0].attributes
  attr.JOINTS_0=add(joints,"VEC4",4)
  attr.WEIGHTS_0=add(weights,"VEC4",4)
  doc.skins=[{joints:bones.map(b=>b.node),skeleton:bones[0].node,inverseBindMatrices:add(new Float32Array(inverse),"MAT4",16)}]
  nodes[0].skin=0
  nodes[0].children=[bones[0].node]
  doc.animations=[]
  function clip(name,duration,tracks){
    const anim={name,samplers:[],channels:[]}
    const n=Math.round(duration*24)
    const seconds=Float32Array.from({length:n+1},(_,i)=>duration*i/n)
    const input=add(seconds,"SCALAR",1)
    doc.accessors[input].min=[0];doc.accessors[input].max=[seconds[n]]
    for(const [bone,path,fn] of tracks){
      const values=[]
      for(let i=0;i<=n;i++)values.push(...fn(i/n*2*Math.PI,i/n))
      const size=path==="rotation"?4:3
      const output=add(new Float32Array(values),"VEC"+size,size)
      anim.channels.push({sampler:anim.samplers.length,target:{node:bones[bone].node,path}})
      anim.samplers.push({input,output,interpolation:"LINEAR"})
    }
    doc.animations.push(anim)
  }
  const {sin,cos}=Math
  function rot(x,y,z){
    const a=x*Math.PI/360,b=y*Math.PI/360,c=z*Math.PI/360
    return [sin(a)*cos(b)*cos(c)+cos(a)*sin(b)*sin(c),cos(a)*sin(b)*cos(c)-sin(a)*cos(b)*sin(c),
      cos(a)*cos(b)*sin(c)+sin(a)*sin(b)*cos(c),cos(a)*cos(b)*cos(c)-sin(a)*sin(b)*sin(c)]
  }
  for(const [name,duration,pitch,turn,tilt,swing,lift] of [
    ["idle",5.2,2,5,3,3,0],["listen",2.6,-4,6,10,4,0],["nod",1.2,13,0,1,3,0],
    ["think",3.2,-7,-13,8,3,0],["work",1.8,8,10,2,4,9],["cheer",1.3,-6,5,5,12,18],
    ["talk",1.6,5,5,3,4,4],["chat",1.9,-3,-9,6,4,6],["explain",2.2,4,8,4,5,16],
    ["shrink",2.1,12,2,-5,2,0],["laugh",1.4,-10,-4,6,6,5],["gaga",1.32,-7,6,5,5,10],
    ["dance",3.05,5,12,9,15,14],["wave",2.4,-4,7,-8,3,19],["shy",2.8,8,-14,8,2,0],
    ["peek",3.4,-3,21,1,3,0],["sway",2.3,1,4,10,10,0],["hug",2.8,4,0,6,5,10],
    ["puzzle",2.6,-4,9,-12,4,0],["proud",2.6,-9,-8,2,5,8]]){
    const beat=t=>(1-cos(t))*.5
    clip(name,duration,[
      [chest,"rotation",t=>rot(1.6*sin(t),2.3*sin(t),Math.min(swing*.45,4)*sin(t))],
      [head,"rotation",t=>rot(pitch*beat(t),turn*sin(t),tilt*beat(t))],
      [tail,"rotation",t=>rot(3*sin(2*t),12*sin(t),10*sin(t)-3*sin(2*t))],
      [left,"rotation",t=>rot(-lift*beat(t),0,-swing*beat(t))],
      [right,"rotation",t=>rot(-lift*.7*beat(t),0,swing*beat(t)+lift*beat(t)*(1+.25*sin(3*t)))],
      [jaw,"scale",t=>[1,["talk","chat","explain","gaga"].includes(name)?.67+.33*cos(6*t):1,1]]
    ])
  }
  clip("jawLevel",1,[[jaw,"scale",(_,u)=>[1,.28+.94*u,1]]])
}
