import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'
import { defineConfig } from 'vite'

// Pages are lazy-loaded in App.jsx, so maps and charts are split into
// separate chunks and only downloaded when needed.
export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: { port: 5173 },
})
