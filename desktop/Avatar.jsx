import React,{useEffect,useRef,useState} from "react"
import * as THREE from "three"
import {GLTFLoader} from "three/addons/loaders/GLTFLoader.js"

const moods={speaking:"talk",listening:"listen",recognizing:"listen",thinking:"think",happy:"cheer",working:"work",error:"puzzle"}

export function Avatar({pet,modelFile,onPortrait}) {
  const ref=useRef(), act=useRef(), latest=useRef(pet), [error,setError]=useState(false)
  const [still,setStill]=useState(false)
  useEffect(()=>{
    const el=ref.current
    let renderer
    try {renderer=new THREE.WebGLRenderer({alpha:true,antialias:true})}
    catch {setError(true);return}
    el.appendChild(renderer.domElement)
    const scene=new THREE.Scene(),camera=new THREE.OrthographicCamera(-1,1,1,-1,0.01,100)
    camera.position.set(0,0,15)
    scene.add(new THREE.HemisphereLight(0xfffaff,0xffdbcd,1.8))
    const key=new THREE.DirectionalLight(0xfff7ed,2.2)
    key.position.set(3,5,5); scene.add(key)
    const rim=new THREE.DirectionalLight(0xe1ddff,2)
    rim.position.set(-4,3,-3);scene.add(rim)
    let mixer,model,active,frame,last=0,closed=false
    function fit(){
      if(!el.clientHeight)return
      const width=el.clientWidth,height=el.clientHeight
      renderer.setPixelRatio(Math.min(devicePixelRatio,2))
      renderer.setSize(width,height)
      const aspect=width/height
      const extent=Math.max(1,(model?.userData.fitWidth||0)/aspect)
      camera.left=-aspect*extent;camera.right=aspect*extent
      camera.top=extent;camera.bottom=-extent;camera.updateProjectionMatrix()
      if(model&&!mixer)renderer.render(scene,camera)
    }
    const resize=new ResizeObserver(fit)
    resize.observe(el)
    function draw(t){
      frame=requestAnimationFrame(draw)
      if(!model || document.hidden || t-last<32)return
      mixer.update(Math.min(0.08,(t-last)/1000));last=t
      renderer.render(scene,camera)
    }
    new GLTFLoader().load(modelFile,g=>{
      if(closed)return
      model=g.scene
      const portrait=Boolean(g.parser.json.asset.extras?.source)
      const stationary=!g.animations.length
      setStill(stationary)
      onPortrait?.(portrait)
      model.rotation.y=portrait?0:stationary?Math.PI*50/180:-0.29
      const box=new THREE.Box3().setFromObject(model,true)
      const size=box.getSize(new THREE.Vector3())
      const scale=(portrait?1.92:1.68)/size.y
      model.userData.fitWidth=size.x*scale*.525
      model.scale.setScalar(scale)
      model.position.copy(box.getCenter(new THREE.Vector3())).multiplyScalar(-scale)
      scene.add(model)
      if(portrait){
        model.traverse(o=>{if(o.isMesh){
          if(modelFile==="avatar.glb")return
          const source=o.material
          o.material=new THREE.MeshBasicMaterial({map:source.map,side:THREE.DoubleSide})
          source.dispose()
        }})
      }
      fit()
      if(stationary)return
      mixer=new THREE.AnimationMixer(model)
      act.current=(name,once=false)=>{
        const clip=g.animations.find(a=>a.name===name)||g.animations[0]
        const next=mixer.clipAction(clip)
        if(active && active!==next)active.fadeOut(0.18)
        next.reset().fadeIn(0.18).setLoop(once?THREE.LoopOnce:THREE.LoopRepeat,once?1:Infinity).play()
        active=next
      }
      mixer.addEventListener("finished",()=>act.current(moods[latest.current.state]||"idle"))
      const {action,state}=latest.current
      act.current(action||moods[state]||"idle",!!action)
      draw(0)
    },undefined,()=>setError(true))
    return ()=>{
      closed=true;resize.disconnect();cancelAnimationFrame(frame);act.current=null
      scene.traverse(o=>{if(o.isMesh){o.geometry.dispose();o.material.map?.dispose();o.material.dispose();o.skeleton?.dispose()}})
      renderer.dispose();renderer.domElement.remove()
    }
  },[modelFile])
  useEffect(()=>{latest.current=pet;act.current?.(pet.action||moods[pet.state]||"idle",!!pet.action)},[pet])

  return <div className="avatar" ref={ref} onClick={()=>act.current?.("wave",true)} style={still?{cursor:"default"}:undefined} title={still?"静态模型":"点击打招呼"}>{error&&"模型暂不可用"}</div>
}
