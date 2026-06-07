import { defineConfig } from "vite";
import uniPlugin from "@dcloudio/vite-plugin-uni";

const uni = typeof uniPlugin === "function" ? uniPlugin : uniPlugin.default;

export default defineConfig({
  base: process.env.BASE_PATH || "/",
  plugins: [uni()],
});
