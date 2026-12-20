import path from "node:path";
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

const shimPath = path.resolve(__dirname, "bridge/remotion-shim.tsx");

export default defineConfig({
  base: "./",
  plugins: [react()],
  resolve: {
    alias: {
      remotion: shimPath,
      "@remotion/three": shimPath,
    },
  },
  build: {
    outDir: "dist",
    emptyOutDir: true,
    target: "es2022",
    sourcemap: false,
  },
});
