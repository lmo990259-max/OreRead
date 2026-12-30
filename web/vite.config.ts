import {defineConfig} from "vite"
export default defineConfig({
  esbuild: {jsx:"automatic"},
  build:{outDir:"../src/oremind/static",emptyOutDir:false,
    rollupOptions:{output:{entryFileNames:"assets/app.js",assetFileNames:"assets/[name][extname]"}}}
})
