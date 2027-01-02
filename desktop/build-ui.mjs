import {build} from "esbuild"
import {fileURLToPath} from "node:url"
import {buildInfo} from "./build-info.mjs"

const root=fileURLToPath(new URL("../",import.meta.url))
await build({
  entryPoints:["src.jsx"],bundle:true,minify:true,outfile:"build/ui/app.js",
  define:{SAC_BUILD_INFO:JSON.stringify(buildInfo(root,process.argv.slice(2)))}
})
