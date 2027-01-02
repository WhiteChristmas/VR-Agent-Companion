import {whaleRest,whaleRequest,whaleBlendSeconds,WhaleTouches,WhaleAttention,glance,PreviewSpeech,previewVowels,WhaleMotionLibrary,speakingClip,seatExitSeconds} from "./whaleBehavior.mjs"
import {GazeExpressionController} from "./gazeController.mjs"
import {WhaleDynamics} from "./dynamics.mjs"
import {applyWhaleLighting} from "./whaleLighting.mjs"
import {loadPreview,previewInfo,disposePreview} from "./diagnostics.mjs"
import {hitsHem,HemSpring,canPullHem,vrmHemJoints} from "./hem.mjs"
import React,{useEffect,useRef,useState} from "react"
import * as THREE from "three"
import {GLTFLoader} from "three/addons/loaders/GLTFLoader.js"

const moods={speaking:"talk",listening:"listen",recognizing:"listen",thinking:"think",happy:"cheer",working:"work",error:"puzzle"}

// Both local portraits already contain painted light. Preserve the painted values
// in linear space, with a soft shadow band and a cool contour on grazing surfaces.
// Lambert supplies the skinned, double-sided normal and the GLTF texture transform.
function portraitMaterial(source,renderer,modelFile){
  const {map}=source
  const isCloth=source.name==="WhaleCloth"
  const isStocking=source.name==="WhaleStocking"
  const isEyelid=source.name==="WhaleEyelid"
  const matType=isEyelid?3.0:isStocking?2.0:isCloth?1.0:0.0
  if(map)map.anisotropy=Math.min(8,renderer.capabilities.getMaxAnisotropy())
  const material=new THREE.MeshLambertMaterial({map,side:isStocking?THREE.FrontSide:THREE.DoubleSide})
  material.customProgramCacheKey=()=>isEyelid?"whale-portrait-eyelid":isStocking?"whale-portrait-stocking":isCloth?"whale-portrait-cloth":"whale-portrait-body"
  material.onBeforeCompile=shader=>{
    // Ease the shadows across the painted eyes and nose. Measure the two
    // supplied portraits in bind space so the mask follows head movement.
    shader.uniforms.faceCenter={value:new THREE.Vector2(modelFile==="whale.glb"?-0.026:0,0.85)}
    shader.uniforms.uMatType={value:matType}
    shader.vertexShader="uniform vec2 faceCenter; varying float faceMask; varying vec2 vClothUv;\n"+shader.vertexShader.replace("#include <begin_vertex>",`
      #include <begin_vertex>
      vClothUv=uv;
      vec2 offset=(position.xy-faceCenter)/vec2(0.064,0.055);
      faceMask=(1.0-smoothstep(0.5,1.0,length(offset)))*smoothstep(0.06,0.09,position.z);
    `)
    shader.fragmentShader="uniform float uMatType; varying float faceMask; varying vec2 vClothUv;\n"+shader.fragmentShader.replace("#include <opaque_fragment>",`
      float keyDot=dot(normal,normalize(vec3(-0.46,0.54,0.78)));
      float lit=smoothstep(-0.12,0.55,keyDot);
      float edge=1.0-smoothstep(0.06,0.45,abs(normal.z));
      vec3 paint=diffuseColor.rgb;
      float luma=dot(paint,vec3(0.2126,0.7152,0.0722));
      paint=mix(vec3(luma),paint,1.105);
      if(uMatType>2.5){
        // 3D eyelid shell matches the soft face lighting with zero dark outline.
        outgoingLight=max(paint,vec3(0.0))*vec3(0.98);
      }else if(uMatType>1.5){
        // Silky matte white stockings: soft peach skin warmth at facing center,
        // crisp snow-white grazing nylon sheen with zero dark outline.
        float stockLit=smoothstep(-0.22,0.68,keyDot);
        float ndotv=clamp(abs(normal.z),0.0,1.0);
        vec3 skinTint=mix(paint,vec3(0.99,0.91,0.90),pow(ndotv,1.7)*0.14);
        vec3 stockLight=mix(vec3(0.68,0.71,0.82),vec3(1.0,0.995,1.0),stockLit);
        vec3 nylonSheen=vec3(0.97,0.98,1.0)*(pow(1.0-ndotv,1.8)*0.22);
        float aboveCuff=smoothstep(.622,.628,vClothUv.y);
        float vBrief=.815+.055*vClothUv.x;
        float isBrief=smoothstep(vBrief-.004,vBrief+.004,vClothUv.y)*(1.0-smoothstep(.946,.954,vClothUv.y));
        vec3 matte=paint*mix(vec3(.77,.72,.76),vec3(1.),stockLit);
        vec3 cottonBrief=paint*mix(vec3(.82,.84,.90),vec3(1.0,1.0,1.0),stockLit);
        vec3 overStocking=mix(matte,cottonBrief,isBrief);
        outgoingLight=mix(max(skinTint,vec3(0.0))*stockLight+nylonSheen,overStocking,aboveCuff);
      }else if(uMatType>0.5){
        // Plush matte fabric: soft wrap diffuse, anti-aliased twill micro-weave,
        // and subtle microfiber sheen on grazing folds.
        float clothLit=smoothstep(-0.28,0.62,keyDot);
        vec2 wuv=vClothUv*360.0;
        vec2 fw=fwidth(wuv);
        float weaveFade=1.0-smoothstep(0.45,1.6,max(fw.x,fw.y));
        float cellPhase=mod(floor(wuv.x)+floor(wuv.y),4.0);
        float warp=sin(3.14159265*fract(wuv.x));
        float weft=sin(3.14159265*fract(wuv.y));
        float weave=(cellPhase<2.0?mix(weft,warp,0.78):mix(warp,weft,0.78))*2.0-1.0;
        paint*=(1.0+0.055*weave*weaveFade);
        vec3 clothLight=mix(vec3(0.62,0.66,0.80),vec3(0.995,0.985,1.0),clothLit);
        float fres=pow(1.0-clamp(abs(normal.z),0.0,1.0),2.4);
        vec3 sheenTint=mix(vec3(0.48,0.52,0.68),vec3(0.96,0.96,1.0),clamp(luma*1.4,0.0,1.0));
        vec3 sheen=sheenTint*(fres*(0.24+0.14*clothLit));
        outgoingLight=max(paint,vec3(0.0))*clothLight+sheen*max(0.08,luma*0.42);
      }else{
        // Gently lift baked crevice dark blotches (armpit/waist) without washing out colors.
        float crevice=smoothstep(0.08,0.015,luma)*(1.0-faceMask)*0.25;
        vec3 lifted=mix(paint,pow(max(paint,vec3(0.0001)),vec3(0.88)),crevice);
        vec3 light=mix(vec3(0.61,0.65,0.79),vec3(0.995,0.98,1.0),lit);
        vec3 shade=mix(light*(1.0-0.26*edge),vec3(0.98),0.8*faceMask);
        outgoingLight=max(lifted,vec3(0.0))*shade;
      }
      #include <opaque_fragment>
    `)
  }
  return material
}

export function Avatar({pet,modelFile,onPreview}) {
  const ref=useRef(), act=useRef(), onPet=useRef(), latest=useRef(pet), gaze=useRef({x:0,y:0}), [error,setError]=useState(false)
  const [still,setStill]=useState(false)
  const [attempt,retry]=useState(0)
  useEffect(()=>{
    const el=ref.current
    onPreview?.({file:modelFile,phase:"loading"})
    function failed(){
      setError(true)
      onPreview?.({file:modelFile,phase:"failed"})
    }
    let renderer
    try {renderer=new THREE.WebGLRenderer({alpha:true,antialias:true})}
    catch {failed();return}
    el.appendChild(renderer.domElement)
    const scene=new THREE.Scene(),camera=new THREE.OrthographicCamera(-1,1,1,-1,0.01,100)
    camera.position.set(0,0,15)
    scene.add(new THREE.HemisphereLight(0xfffaff,0xffdbcd,1.8))
    const key=new THREE.DirectionalLight(0xfff7ed,2.2)
    key.position.set(3,5,5); scene.add(key)
    const rim=new THREE.DirectionalLight(0xe1ddff,2)
    rim.position.set(-4,3,-3);scene.add(rim)
    let mixer,model,active,frame,last=0,closed=false,curX=0,curY=0,eyeX=0,eyeY=0
    let head,horizontal,vertical,blinker,seatExit=null
    let dynamics,grippedSkirt,foldIndex
    let isVrm=false,headMeshes=[]
    let whale=false,touches,attention,speech=new PreviewSpeech()
    const overrides=[]
    function restoreFace(){
      for(const {weights,index,base} of overrides)weights[index]=base
      overrides.length=0
    }
    function overlayFace(mesh,index,value){
      const weights=mesh.morphTargetInfluences
      overrides.push({weights,index,base:weights[index]})
      weights[index]=value
    }
    let nextBlink=performance.now()+2800, blinkStart=-1
    const cloth=new HemSpring(),hemJoints=[]
    let grip=null,dragged=false
    const hemActive=()=>hemJoints.length>0&&active!=null&&canPullHem(active.getClip().name,isVrm)
    function grab(e){
      touches?.begin(e)
      dragged=false
      if(!hemActive()||!e.isPrimary||e.button!==0)return
      const rect=el.getBoundingClientRect()
      const height=.96*rect.height/camera.top
      if(!hitsHem((e.clientX-rect.left-rect.width/2)/height,(e.clientY-rect.top-rect.height/2)/height))return
      grip={id:e.pointerId,x:e.clientX,y:e.clientY,height}
      el.setPointerCapture(e.pointerId)
    }
    function pull(e){
      touches?.move(e)
      if(!grip||grip.id!==e.pointerId)return
      const dx=e.clientX-grip.x,dy=e.clientY-grip.y
      if(!dragged&&Math.hypot(dx,dy)<4)return
      dragged=true
      cloth.pull(dx/grip.height,dy/grip.height)
    }
    function release(e){
      if(e)touches?.release(e)
      if(e&&e.pointerId!==grip?.id)return
      grip=null
      cloth.release()
    }
    function click(e){
      if(dragged){e.stopPropagation();dragged=false;return}
      if(!whale)return
      // Don't let the generic React greeting interrupt a turn or seated exit.
      e.stopPropagation()
      const box=el.getBoundingClientRect(),h=.96*box.height/camera.top
      const mx=(e.clientX-box.left-box.width/2)/h,my=(e.clientY-box.top-box.height/2)/h
      const reaction=touches.accept(mx,my,{
        clip:active?.getClip().name??"",time:active?.time,
        blocked:Boolean(seatExit||moods[latest.current.state]||document.hidden)
      })
      if(reaction)act.current?.(reaction,true)
    }
    const handlers={pointerdown:grab,pointermove:pull,pointerup:release,pointercancel:release,lostpointercapture:release,click}
    for(const [type,fn] of Object.entries(handlers))el.addEventListener(type,fn,true)
    const headBase=new THREE.Quaternion(),chestBase=new THREE.Quaternion(),turn=new THREE.Quaternion(),angles=new THREE.Euler()
    let gazeCtl=new GazeExpressionController()
    let chest=null
    function fit(){
      const width=el.clientWidth,height=el.clientHeight
      if(!width||!height)return
      // Resolve thin hair and embroidery even on a 1x display. Bound the
      // physical pixel count for maximized WebView windows.
      const ratio=model?.userData.painted?Math.max(1,Math.sqrt(2400000/(width*height))):devicePixelRatio
      renderer.setPixelRatio(Math.min(2,ratio))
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
      const dt=Math.min(0.08,(t-last)/1000)
      // Three skips unchanged property writes. Return each override before
      // sampling the next clip so a vowel or blink cannot get stuck.
      restoreFace()
      dynamics?.restore()
      if(head)head.quaternion.copy(headBase)
      if(chest)chest.quaternion.copy(chestBase)
      const clipName=active?.getClip().name
      const focus=gaze.current
      const phase=moods[latest.current.state]||"idle"
      const attending=whale&&(phase==="listen"||phase==="think")
      const talking=whale?phase==="talk":clipName==="talk"||(isVrm&&speakingClip(clipName))
      const gs=gazeCtl.step(dt,{
        x:focus.x||0,y:focus.y||0,pointing:Boolean(focus.pointing)||attending||(whale&&talking),
        clip:clipName||"idle",talking,attending
      })
      const shift=whale?attention.step(dt,phase,focus.x)||
        (phase==="idle"&&clipName==="idle"&&!focus.pointing?glance(t/1000):0):0
      eyeX=Math.max(-1,Math.min(1,gs.eyeX+shift))
      eyeY=Math.max(-1,Math.min(1,gs.eyeY-Math.abs(shift)*.48))
      if(horizontal)horizontal.time=(1+eyeX)*.5
      if(vertical)vertical.time=(1+eyeY)*.5
      const blinkVal=(blinker||headMeshes.length)?gs.blink:0
      if(blinker)blinker.time=blinkVal
      if(seatExit){
        const exit=seatExit
        exit.elapsed+=dt
        active.time=seatExitSeconds(exit.at,exit.elapsed)
        if(active.time===0||active.time===10){
          seatExit=null
          act.current(exit.name,exit.once)
        }
      }
      for(const {bone,base} of hemJoints)bone.quaternion.copy(base)
      mixer.update(dt);last=t
      if(advanceRoutine){
        advanceRoutine=false
        if(routine)act.current?.(routine)
      }
      const vowels=speech.step(dt,talking,attending)
      const driveMouth=whale&&(attending||talking||speech.release>0)
      for(const hm of headMeshes){
        const morph=hm.morphTargetDictionary,weights=hm.morphTargetInfluences
        if(blinkVal>0)overlayFace(hm,morph.EA_blink,Math.max(blinkVal,weights[morph.EA_blink]))
        if(gs.browLift>0&&morph.EA_brow_surprised!=null)overlayFace(hm,morph.EA_brow_surprised,Math.min(1,weights[morph.EA_brow_surprised]+gs.browLift))
        if(gs.browRelax>0&&morph.EA_brow_relaxed!=null)overlayFace(hm,morph.EA_brow_relaxed,Math.min(1,weights[morph.EA_brow_relaxed]+gs.browRelax))
        if(gs.microSmile>0&&morph.EA_happy_mouth!=null)overlayFace(hm,morph.EA_happy_mouth,Math.min(1,weights[morph.EA_happy_mouth]+gs.microSmile))
        for(let i=0;i<vowels.length;i++){
          const index=morph[previewVowels[i]]
          if(index!=null&&(driveMouth||vowels[i]>weights[index]))overlayFace(hm,index,vowels[i])
        }
      }
      if(grip&&!hemActive())release()
      if(hemJoints.length>0){
        if(isVrm&&!hemActive())cloth.reset()
        else cloth.step(dt)
        const l=cloth.lift,s=cloth.side
        for(const {bone,base,pitch,liftRoll,sideDir,sideRoll,worldRest,worldRestInv} of hemJoints){
          base.copy(bone.quaternion)
          const roll=sideDir===0?sideRoll*s:sideDir*(liftRoll*l+sideRoll*Math.max(0,sideDir*s))
          turn.setFromEuler(angles.set(-pitch*l*Math.PI/180,0,roll*Math.PI/180))
          if(isVrm&&worldRest&&worldRestInv){
            turn.premultiply(worldRestInv).multiply(worldRest)
          }
          bone.quaternion.multiply(turn)
        }
      }
      if(chest){
        chestBase.copy(chest.quaternion)
        const pitchSign=isVrm?1:-1
        chest.quaternion.multiply(turn.setFromEuler(angles.set(pitchSign*gs.bodyPitch,gs.bodyYaw,0)))
      }
      if(head){
        headBase.copy(head.quaternion)
        const pitchSign=isVrm?1:-1
        head.quaternion.multiply(turn.setFromEuler(angles.set(pitchSign*gs.headPitch,gs.headYaw,gs.headRoll)))
      }
      dynamics?.step(dt,active?.getClip().name,grippedSkirt?.morphTargetInfluences?.[foldIndex])
      renderer.render(scene,camera)
    }
    let seatTimer,routine=null,advanceRoutine=false,library
    const bodyActions=new Set()
    function visibility(){
      if(!document.hidden){
        // Resume the current state, without replaying a one-shot gesture.
        library?.resume()
        onPet.current?.(latest.current)
        return
      }
      clearTimeout(seatTimer)
      release()
      cloth.reset()
      dragged=false
      touches=new WhaleTouches()
      attention=new WhaleAttention()
      gaze.current={x:0,y:0}
      gazeCtl.reset()
      speech=new PreviewSpeech()
      seatExit=null
      restoreFace()
      // Include actions still fading out, but keep the paused eye layers.
      for(const action of bodyActions)action.stop()
      bodyActions.clear()
      active=null
    }
    const request=new AbortController()
    let pending=true
    loadPreview(modelFile,request.signal,bytes=>new GLTFLoader().parseAsync(bytes,"./")).then(({g,sha256})=>{
      if(closed){disposePreview(g.scene);return}
      model=g.scene
      const info=previewInfo(modelFile,g,sha256)
      const {portrait,stationary}=info
      setStill(stationary)
      const baseYaw=portrait?0:stationary?Math.PI*50/180:-0.29
      model.userData.baseYaw=baseYaw
      model.rotation.y=baseYaw
      const box=new THREE.Box3().setFromObject(model,true)
      const size=box.getSize(new THREE.Vector3())
      if(!Number.isFinite(size.y)||size.y<=0)throw Error("Empty preview model")
      const scale=(portrait?1.92:1.68)/size.y
      model.userData.fitWidth=size.x*scale*.525
      model.scale.setScalar(scale)
      model.position.copy(box.getCenter(new THREE.Vector3())).multiplyScalar(-scale)
      scene.add(model)
      if(portrait&&modelFile!=="avatar.glb"){
        isVrm=Boolean(g.parser.json.asset.extras?.vrm)
        model.userData.painted=true
        model.traverse(o=>{if(o.isMesh){
          const source=o.material
          if(isVrm){
            // GLTFLoader has already resolved anisotropy, sheen, vertex tint
            // and the separate iris/knit roughness maps. Preserve those layers.
            for(const map of [source.map,source.normalMap,source.roughnessMap]){
              if(map)map.anisotropy=Math.min(8,renderer.capabilities.getMaxAnisotropy())
            }
            if(source.name==="ContactShadow"){
              source.depthWrite=false
              source.forceSinglePass=true
            }
            const lit=applyWhaleLighting(source,g.parser.json.asset.extras?.whaleLighting)
            if(!lit&&source.isMeshStandardMaterial&&(source.name.startsWith("Material_head")||source.name==="Material_skin_unified"||source.name==="DeepSeek_Mouth_LipSkin")){
              // Soft fill on the diffuse layer leaves the specular eye response intact.
              source.onBeforeCompile=shader=>{
                shader.fragmentShader=shader.fragmentShader.replace("#include <opaque_fragment>",`
                  outgoingLight += (diffuseColor.rgb - totalDiffuse) * .68;
                  #include <opaque_fragment>
                `)
              }
            }
            if(o.morphTargetDictionary?.EA_blink!==undefined)headMeshes.push(o)
          }else{
            o.material=portraitMaterial(source,renderer,modelFile)
          }
          if(o.material!==source)source.dispose()
        }})
      }
      fit()
      if(stationary)return info
      mixer=new THREE.AnimationMixer(model)
      model.traverse(o=>{
        if(o.isBone&&o.name.toLowerCase()==="head")head=o
        if(o.isBone&&o.name.toLowerCase()==="chest")chest=o
      })
      if(head)headBase.copy(head.quaternion)
      if(chest)chestBase.copy(chest.quaternion)
      if(portrait&&modelFile==="whale.glb"){
        model.updateMatrixWorld(true)
        // GLTFLoader sanitizes punctuation such as the dot in upper_arm.L.
        const bones=new Map()
        model.traverse(o=>{
          if(!o.isBone)return
          const index=g.parser.associations.get(o)?.nodes
          bones.set(g.parser.json.nodes[index]?.name??o.name,o)
        })
        if(isVrm)dynamics=new WhaleDynamics(bones)
        if(g.parser.json.asset.extras?.greetingGrip?.length){
          model.traverse(o=>{
            const index=o.morphTargetDictionary?.GreetingFold
            if(!grippedSkirt&&index!=null){grippedSkirt=o;foldIndex=index}
          })
        }
        const spec=isVrm?vrmHemJoints:[
          ["SkirtFront",58,0,0,8],
          ["HemFront",85,0,0,14],
          ["SkirtRight",16,8,1,4],
          ["HemRight",16,12,1,6],
          ["SkirtLeft",16,8,-1,4],
          ["HemLeft",16,12,-1,6],
        ]
        for(const [name,pitch,liftRoll,sideDir,sideRoll] of spec){
          const bone=bones.get(name)
          if(bone?.isBone){
            const worldRest=isVrm?bone.getWorldQuaternion(new THREE.Quaternion()):null
            const worldRestInv=worldRest?worldRest.clone().invert():null
            hemJoints.push({bone,base:bone.quaternion.clone(),pitch,liftRoll,sideDir,sideRoll,worldRest,worldRestInv})
          }
        }
        if(hemJoints.length!==spec.length)hemJoints.length=0
      }
      function gazeLayer(name){
        const clip=g.animations.find(a=>a.name===name)
        if(!clip)return
        const layer=mixer.clipAction(clip)
        layer.time=.5
        layer.paused=true
        return layer.play()
      }
      horizontal=gazeLayer("gazeLevel")
      vertical=gazeLayer("gazePitch")
      const blinkClip=g.animations.find(a=>a.name==="blinkLevel")
      if(blinkClip&&!headMeshes.length){
        blinker=mixer.clipAction(blinkClip)
        blinker.time=0
        blinker.paused=true
        blinker.play()
      }
      const canSit=g.animations.some(a=>a.name==="sitSeiza")
      let restRound=0
      const clips=new Set(g.animations.map(a=>a.name))
      const hasHabits=isVrm&&clips.has("tailGreeting")
      library=hasHabits?new WhaleMotionLibrary(clips):null
      whale=isVrm&&modelFile==="whale.glb"
      if(whale){
        touches=new WhaleTouches()
        attention=new WhaleAttention()
        gazeCtl=new GazeExpressionController({anchorBody:true})
        document.addEventListener("visibilitychange",visibility)
      }
      // Follow playback rather than wall time, including hidden and low-FPS windows.
      mixer.addEventListener("loop",({action})=>{
        if(action===active&&routine)advanceRoutine=true
      })
      act.current=(name,once=false)=>{
        clearTimeout(seatTimer)
        if(whale&&document.hidden)return
        routine=null
        advanceRoutine=false
        // Keep the latest request while the legs follow the original arc to standing.
        if(active?.getClip().name==="sitSeiza"&&active.time>0&&active.time<10&&name!=="sitSeiza"){
          active.paused=true
          seatExit??={at:active.time,elapsed:0}
          seatExit.name=name
          seatExit.once=once
          return
        }
        seatExit=null
        if(canSit&&name==="idle"&&!once){
          const schedule=()=>{
            if(grip){seatTimer=setTimeout(schedule,800);return}
            const move=hasHabits?whaleRest(clips,restRound):"sitSeiza"
            restRound++
            if(move)act.current?.(move,true)
          }
          seatTimer=setTimeout(schedule,restRound===0?2200:hasHabits?5500:35000)
        }
        const selected=once?null:library?.next(name)
        const clip=g.animations.find(a=>a.name===(selected||name))||
          ((whale||library)&&g.animations.find(a=>a.name==="idle"))||g.animations[0]
        if(selected)routine=name
        const next=mixer.clipAction(clip)
        if(whale)bodyActions.add(next)
        if(selected&&active===next&&next.loop===THREE.LoopRepeat&&next.isRunning())return
        const blend=whale?whaleBlendSeconds(active?.getClip().name,clip.name):.18
        if(active && active!==next)active.fadeOut(blend)
        next.reset().fadeIn(blend).setLoop(once?THREE.LoopOnce:THREE.LoopRepeat,once?1:Infinity).play()
        active=next
      }
      mixer.addEventListener("finished",({action})=>{
        if(action===active)act.current(moods[latest.current.state]||"idle")
      })
      onPet.current=(pet,previous)=>{
        const request=whale?whaleRequest(pet,previous):pet
        if(!request)return
        if(whale||!previous||pet.action||previous.action||pet.state!==previous.state)
          act.current(request.action||moods[request.state]||"idle",!!request.action)
      }
      onPet.current(latest.current)
      draw(0)
      return info
    }).then(info=>{
      if(closed)return
      pending=false
      onPreview?.(info)
    }).catch(()=>{
      if(closed)return
      pending=false
      close()
      failed()
    })
    function close(){
      if(closed)return
      closed=true
      request.abort()
      if(pending)onPreview?.({file:modelFile,phase:"cancelled"})
      clearTimeout(seatTimer)
      document.removeEventListener("visibilitychange",visibility)
      onPet.current=null
      gaze.current={x:0,y:0}
      for(const [type,fn] of Object.entries(handlers))el.removeEventListener(type,fn,true)
      resize.disconnect();cancelAnimationFrame(frame);act.current=null
      disposePreview(model)
      renderer.dispose()
      renderer.forceContextLoss()
      renderer.domElement.remove()
    }
    return close
  },[modelFile,onPreview,attempt])
  useEffect(()=>{
    const previous=latest.current
    latest.current=pet
    onPet.current?.(pet,previous)
  },[pet])

  function onPointerMove(e){
    const rect=e.currentTarget.getBoundingClientRect()
    if(!rect.width||!rect.height)return
    const nx=Math.max(-1,Math.min(1,((e.clientX-rect.left)/rect.width)*2-1))
    const ny=Math.max(-1,Math.min(1,1-((e.clientY-rect.top)/rect.height)*2))
    gaze.current={x:nx,y:ny,pointing:true}
  }
  function onPointerLeave(){gaze.current={x:0,y:0}}

  return <div className="avatar" ref={ref} onPointerMove={onPointerMove} onPointerLeave={onPointerLeave} onClick={()=>act.current?.("wave",true)} style={still?{cursor:"default"}:undefined} title={error?"模型暂不可用":still?"静态模型":"点击打招呼"}>
    {error&&<button type="button" onClick={e=>{e.stopPropagation();setError(false);retry(n=>n+1)}}>加载失败，点击重试</button>}
  </div>
}
