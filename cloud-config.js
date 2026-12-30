// JEE Intelligence — Web Cloud Sync Configuration
// ------------------------------------------------------------------
// Pre-configured with your LIVE Cloudflare Worker + D1 database:
//   https://jee-intelligence-api.thehsiddarth.workers.dev/api/v1
//
// Every visitor on thehsiddarth.com/JEE-INTLG/app.html automatically
// gets real online email/password accounts and cross-device sync
// powered by Cloudflare D1 (apac region) with zero setup required.
//
// NEVER put private API keys or admin secrets in this file!

window.JEE_CLOUD_CONFIG = {
  provider: "fastapi",
  supabaseUrl: "",
  supabaseAnonKey: "",
  fastapiUrl: "https://jee-intelligence-api.thehsiddarth.workers.dev/api/v1",
};
