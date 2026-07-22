import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// https://vite.dev/config/
// Test configuration lives in vitest.config.ts rather than here: Vitest ships
// its own nested Vite, whose plugin types don't unify with the Vite 8 this
// project builds with, so mixing the two configs breaks `tsc -b`.
export default defineConfig({
  plugins: [react()],
})
