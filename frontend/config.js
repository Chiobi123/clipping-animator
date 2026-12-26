// Frontend runtime config.
// Local FastAPI serves same-origin (localhost/127.0.0.1) with backend available.
// Netlify/static hosting defaults to disconnected/demo mode (no public backend).
// To connect a local backend in the future, use an approved secure connection architecture and set API_BASE_URL explicitly.
(function () {
  var host = (location.hostname || "").toLowerCase();
  var isLocal = host === "127.0.0.1" || host === "localhost";
  window.APP_CONFIG = Object.assign({
    API_BASE_URL: isLocal ? "" : "", // same-origin locally; empty on static hosting (disconnected)
    DEPLOYMENT_MODE: isLocal ? "local" : "static",
    ALLOW_REMOTE_API: false
  }, window.APP_CONFIG || {});
})();
