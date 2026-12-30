import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// Relative paths, so that the built page works under any address of the test machine.
export default defineConfig({ base: "./", plugins: [react()] });
