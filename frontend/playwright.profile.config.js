// Front-end profile: not a test of the app, so it has its own folder and config.
//   npm run build -- --profile && npx playwright test -c playwright.profile.config.js
import { defineConfig } from "@playwright/test";
import base from "./playwright.config";

export default defineConfig({
  ...base,
  testDir: "./profile",
  testMatch: "*.profile.js",
  workers: 1,
});
