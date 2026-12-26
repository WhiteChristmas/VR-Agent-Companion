// Prepare locally supplied AI Girls 3D v1.0.0 GLBs. Never download or publish assets.
import {rigWhale} from "./whale_rig.mjs"
import {readFileSync,writeFileSync} from "node:fs"
import {createHash} from "node:crypto"
import {MeshoptSimplifier as opt} from "../build/portraits/node_modules/meshoptimizer/index.js"

const sources = {
  deepseek:["whale","97e6f53654606d5b38824957013aef253e5f8092f15ae0a14b740ae3daf367ed"],
  chatgpt:["dragon","c620f232a45d70c91fc7ad0477a0792c6ce82354da9bc78cd0fd894fbc76bf0d"]
}
await opt.ready
for(const [name,[role,hash]] of Object.entries(sources)){
  const file=readFileSync("build/portraits/"+name+"-classic.glb")
  if(createHash("sha256").update(file).digest("hex")!==hash)throw Error("Unexpected input: "+name)
  const end=20+file.readUInt32LE(12)
  const doc=JSON.parse(file.toString("utf8",20,end))
  const views=doc.bufferViews
  const array=(i,T=Float32Array)=>new T(file.buffer,file.byteOffset+end+8+views[i].byteOffset,views[i].byteLength/4)
  const pos=array(1), normals=array(2), uv=array(3), faces=array(4,Uint32Array)
  const [indices,err]=opt.simplifyWithAttributes(faces,pos,3,uv,2,[.15,.15],null,360000,.02,["RegularizeLight","PreserveFolds"])
  const [remap,count]=opt.compactMesh(indices)
  console.log(role,count,"vertices",indices.length/3,"triangles",err)
  const texture=file.subarray(end+8,end+8+views[0].byteLength)
  const buffers=[texture,Buffer.alloc((-texture.length)&3)]
  let offset=texture.length+buffers[1].length
  function store(i,data){
    const bytes=Buffer.from(data.buffer,data.byteOffset,data.byteLength)
    Object.assign(views[i],{byteOffset:offset,byteLength:bytes.length})
    buffers.push(bytes)
    offset+=bytes.length
  }
  let positions
  for(const [idx,src,size] of [[1,pos,3],[2,normals,3],[3,uv,2]]){
    const out=new Float32Array(count*size)
    const lo=[Infinity,Infinity,Infinity],hi=lo.map(x=>-x)
    for(let i=0;i<remap.length;i++){
      const dest=remap[i]
      if(dest>=count)continue
      for(let j=0;j<size;j++){
        // Both classic meshes face +X. Rotate positions and normals to +Z.
        const v=size===2 || j===1 ? src[i*size+j] : j===0 ? -src[i*size+2] : src[i*size]
        out[dest*size+j]=v
        if(idx===1){lo[j]=Math.min(lo[j],v);hi[j]=Math.max(hi[j],v)}
      }
    }
    doc.accessors[idx-1].count=count
    if(idx===1)Object.assign(doc.accessors[0],{min:lo,max:hi})
    if(idx===1)positions=out
    store(idx,out)
  }
  store(4,indices)
  doc.accessors[3].count=indices.length
  if(role==="whale")rigWhale(doc,positions,indices,(data,type,width)=>{
    const bufferView=views.length
    views.push({buffer:0})
    store(bufferView,data)
    return doc.accessors.push({bufferView,type,count:data.length/width,componentType:data instanceof Uint16Array?5123:5126})-1
  })
  doc.buffers[0].byteLength=offset
  doc.asset.copyright="AI Girls 3D / ZipZipPipe"+(role==="whale"?" / 上善无形 / CC BY-NC-SA 4.0":" / noncommercial local display")
  doc.asset.extras={source:"https://github.com/dora2114/ai-girls-3d/blob/main/NOTICE.md",change:role==="whale"?"mesh simplification, front alignment, skin and animations":"mesh simplification and front alignment"}
  const json=Buffer.from(JSON.stringify(doc))
  const padded=Buffer.concat([json,Buffer.alloc((-json.length)&3,32)])
  const header=Buffer.from(new Uint32Array([0x46546c67,2,28+padded.length+offset,padded.length,0x4e4f534a]).buffer)
  const bin=Buffer.from(new Uint32Array([offset,0x004e4942]).buffer)
  writeFileSync("app/src/main/assets/"+role+"-portrait.glb",Buffer.concat([header,padded,bin,...buffers]))
}
