import {defineConfig, loadEnv} from "vite"
import tailwind from "@tailwindcss/vite"
import ask from "./api/ask.js"
import upload from "./api/upload.js"
import {fileURLToPath} from "node:url"

export default defineConfig(({mode}) => {
  const env = loadEnv(mode,fileURLToPath(new URL("../",import.meta.url)),"GEMINI_")
  for (const name of ["GEMINI_API_KEY","GEMINI_MODEL"]) {
    if (env[name]) process.env[name] ??= env[name]
  }
  return {plugins:[tailwind(),{name:"local-pdf-api",configureServer(server) {
    server.middlewares.use("/api/upload",upload)
    server.middlewares.use("/api/ask",ask)
  }}]}
})
