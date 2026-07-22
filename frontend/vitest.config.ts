import { defineConfig } from 'vitest/config'

// Deliberately plugin-free. The units worth testing here are pure — tier
// logic, immutable field updates, quote location, value comparison — so the
// suite needs neither the React plugin nor a DOM, and skipping both keeps
// Vitest's bundled Vite from colliding with the one used for builds.
export default defineConfig({
  test: {
    environment: 'node',
    include: ['src/**/*.test.ts'],
  },
})
