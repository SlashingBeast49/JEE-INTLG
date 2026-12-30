// JEE Intelligence — Cloudflare Worker + D1 Cloud Sync API
// Password hashing: Web Crypto PBKDF2-SHA256 (100,000 iterations, unique 16-byte salt)
// Session tokens: 32-byte CSPRNG, only SHA-256 hash stored in D1.
// Zero secrets hardcoded. All SQL strictly parameterized.

const PBKDF2_ITERATIONS = 100000;
const SESSION_TTL_MS = 30 * 24 * 60 * 60 * 1000; // 30 days
const MAX_BODY_BYTES = 2 * 1024 * 1024; // 2 MB
const SESSION_COOKIE = "jee_cf_session";

function isAllowedOrigin(origin) {
  if (!origin) return false;
  try {
    const u = new URL(origin);
    if (u.hostname === "thehsiddarth.com" || u.hostname.endsWith(".thehsiddarth.com")) return true;
    if (u.hostname.endsWith(".github.io")) return true;
    if (u.hostname === "localhost" || u.hostname === "127.0.0.1") return true;
  } catch {
    return false;
  }
  return false;
}

function corsHeaders(request) {
  const origin = request.headers.get("Origin") || "";
  const allowOrigin = isAllowedOrigin(origin) ? origin : "https://thehsiddarth.com";
  return {
    "Access-Control-Allow-Origin": allowOrigin,
    "Access-Control-Allow-Credentials": "true",
    "Access-Control-Allow-Methods": "GET, POST, PUT, DELETE, OPTIONS",
    "Access-Control-Allow-Headers": "Content-Type, Authorization, X-CSRF-Token",
    "Vary": "Origin",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "strict-origin-when-cross-origin",
  };
}

function jsonResponse(request, data, status = 200, extraHeaders = {}) {
  return new Response(JSON.stringify(data), {
    status,
    headers: {
      "Content-Type": "application/json; charset=utf-8",
      ...corsHeaders(request),
      ...extraHeaders,
    },
  });
}

function toHex(bytes) {
  return Array.from(new Uint8Array(bytes))
    .map((b) => b.toString(16).padStart(2, "0"))
    .join("");
}

function fromHex(hex) {
  const out = new Uint8Array(hex.length / 2);
  for (let i = 0; i < out.length; i++) {
    out[i] = parseInt(hex.slice(i * 2, i * 2 + 2), 16);
  }
  return out;
}

function timingSafeEqualBytes(a, b) {
  if (a.byteLength !== b.byteLength) return false;
  if (crypto.subtle && typeof crypto.subtle.timingSafeEqual === "function") {
    return crypto.subtle.timingSafeEqual(a, b);
  }
  let diff = 0;
  for (let i = 0; i < a.byteLength; i++) diff |= a[i] ^ b[i];
  return diff === 0;
}

async function sha256Hex(raw) {
  const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(raw));
  return toHex(digest);
}

async function hashPassword(password, saltHex = null) {
  const salt = saltHex ? fromHex(saltHex) : crypto.getRandomValues(new Uint8Array(16));
  const key = await crypto.subtle.importKey(
    "raw",
    new TextEncoder().encode(password),
    "PBKDF2",
    false,
    ["deriveBits"]
  );
  const bits = await crypto.subtle.deriveBits(
    { name: "PBKDF2", salt, iterations: PBKDF2_ITERATIONS, hash: "SHA-256" },
    key,
    256
  );
  return `pbkdf2$${PBKDF2_ITERATIONS}$${toHex(salt)}$${toHex(bits)}`;
}

async function verifyPassword(password, storedHash) {
  const parts = String(storedHash || "").split("$");
  if (parts.length !== 4 || parts[0] !== "pbkdf2") return false;
  const candidate = await hashPassword(password, parts[2]);
  const a = new TextEncoder().encode(candidate);
  const b = new TextEncoder().encode(storedHash);
  return timingSafeEqualBytes(a, b);
}

function generateSessionToken() {
  return toHex(crypto.getRandomValues(new Uint8Array(32)));
}

function extractToken(request) {
  const auth = request.headers.get("Authorization") || "";
  if (auth.toLowerCase().startsWith("bearer ")) {
    return auth.slice(7).trim();
  }
  const cookie = request.headers.get("Cookie") || "";
  const match = cookie.split(";").map((s) => s.trim()).find((s) => s.startsWith(`${SESSION_COOKIE}=`));
  return match ? decodeURIComponent(match.slice(SESSION_COOKIE.length + 1)) : "";
}

function buildSessionCookie(rawToken, clear = false) {
  if (clear) {
    return `${SESSION_COOKIE}=; HttpOnly; Secure; SameSite=None; Path=/; Max-Age=0`;
  }
  return `${SESSION_COOKIE}=${encodeURIComponent(rawToken)}; HttpOnly; Secure; SameSite=None; Path=/; Max-Age=${Math.floor(SESSION_TTL_MS / 1000)}`;
}

async function readJsonSafe(request) {
  const len = Number(request.headers.get("Content-Length") || 0);
  if (len > MAX_BODY_BYTES) {
    return { error: "Payload too large (max 2 MB).", status: 413 };
  }
  const text = await request.text();
  if (text.length > MAX_BODY_BYTES) {
    return { error: "Payload too large (max 2 MB).", status: 413 };
  }
  try {
    return { data: text ? JSON.parse(text) : {} };
  } catch {
    return { error: "Invalid JSON request body.", status: 400 };
  }
}

async function requireAuth(request, env) {
  const rawToken = extractToken(request);
  if (!rawToken) return null;
  const tokenHash = await sha256Hex(rawToken);
  const nowIso = new Date().toISOString();
  const row = await env.DB.prepare(
    `SELECT s.id AS session_id, s.expires_at, s.revoked_at,
            u.id, u.full_name, u.email, u.role, u.email_verified, u.created_at, u.last_login_at
       FROM sessions s
       JOIN users u ON u.id = s.user_id
      WHERE s.token_hash = ?`
  ).bind(tokenHash).first();
  if (!row || row.revoked_at || row.expires_at <= nowIso) return null;
  return row;
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    const path = url.pathname.replace(/\/+$/, "") || "/";
    const method = request.method.toUpperCase();

    if (method === "OPTIONS") {
      return new Response(null, { status: 204, headers: corsHeaders(request) });
    }

    try {
      // Health
      if (method === "GET" && (path === "/api/v1/health" || path === "/")) {
        const dbCheck = await env.DB.prepare("SELECT 1 AS ok").first();
        return jsonResponse(request, {
          status: "ok",
          service: "jee-intelligence-cloudflare-api",
          database: dbCheck?.ok === 1 ? "d1_connected" : "error",
          password_algorithm: "pbkdf2-sha256-100k",
          ai_provider: "browser_local_and_sympy_ready",
        });
      }

      // Sign up
      if (method === "POST" && path === "/api/v1/auth/signup") {
        const parsed = await readJsonSafe(request);
        if (parsed.error) return jsonResponse(request, { detail: parsed.error }, parsed.status);
        const fullName = String(parsed.data.full_name || "").trim().slice(0, 160);
        const email = String(parsed.data.email || "").trim().toLowerCase();
        const password = String(parsed.data.password || "");
        const confirm = String(parsed.data.confirm_password ?? password);

        if (fullName.length < 2) return jsonResponse(request, { detail: "Full name must be at least 2 characters." }, 400);
        if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) return jsonResponse(request, { detail: "Please enter a valid email address." }, 400);
        if (password.length < 8) return jsonResponse(request, { detail: "Password must be at least 8 characters." }, 400);
        if (password !== confirm) return jsonResponse(request, { detail: "Passwords do not match." }, 400);

        const existing = await env.DB.prepare("SELECT id FROM users WHERE email = ?").bind(email).first();
        if (existing) return jsonResponse(request, { detail: "An account with this email already exists." }, 409);

        const userId = crypto.randomUUID();
        const nowIso = new Date().toISOString();
        const pwHash = await hashPassword(password);
        const rawToken = generateSessionToken();
        const tokenHash = await sha256Hex(rawToken);
        const sessionId = crypto.randomUUID();
        const expiresAt = new Date(Date.now() + SESSION_TTL_MS).toISOString();

        await env.DB.batch([
          env.DB.prepare(
            "INSERT INTO users (id, full_name, email, password_hash, role, email_verified, created_at, last_login_at) VALUES (?, ?, ?, ?, 'student', 0, ?, ?)"
          ).bind(userId, fullName, email, pwHash, nowIso, nowIso),
          env.DB.prepare(
            "INSERT INTO sessions (id, user_id, token_hash, expires_at, created_at) VALUES (?, ?, ?, ?, ?)"
          ).bind(sessionId, userId, tokenHash, expiresAt, nowIso),
          env.DB.prepare(
            "INSERT INTO student_workspaces (user_id, workspace_json, updated_at) VALUES (?, '{}', ?)"
          ).bind(userId, nowIso),
        ]);

        console.log(JSON.stringify({ event: "auth.signup", status: "success" }));
        return jsonResponse(
          request,
          {
            message: "Cloud account created and synced.",
            access_token: rawToken,
            user: { id: userId, full_name: fullName, email, role: "student", email_verified: false, created_at: nowIso },
          },
          201,
          { "Set-Cookie": buildSessionCookie(rawToken) }
        );
      }

      // Sign in
      if (method === "POST" && path === "/api/v1/auth/signin") {
        const parsed = await readJsonSafe(request);
        if (parsed.error) return jsonResponse(request, { detail: parsed.error }, parsed.status);
        const email = String(parsed.data.email || "").trim().toLowerCase();
        const password = String(parsed.data.password || "");

        const user = await env.DB.prepare(
          "SELECT id, full_name, email, password_hash, role, email_verified, created_at FROM users WHERE email = ?"
        ).bind(email).first();

        if (!user || !(await verifyPassword(password, user.password_hash))) {
          console.log(JSON.stringify({ event: "auth.signin", status: "failed" }));
          return jsonResponse(request, { detail: "Invalid email address or password." }, 401);
        }

        const nowIso = new Date().toISOString();
        const rawToken = generateSessionToken();
        const tokenHash = await sha256Hex(rawToken);
        const sessionId = crypto.randomUUID();
        const expiresAt = new Date(Date.now() + SESSION_TTL_MS).toISOString();

        await env.DB.batch([
          env.DB.prepare("UPDATE users SET last_login_at = ? WHERE id = ?").bind(nowIso, user.id),
          env.DB.prepare(
            "INSERT INTO sessions (id, user_id, token_hash, expires_at, created_at) VALUES (?, ?, ?, ?, ?)"
          ).bind(sessionId, user.id, tokenHash, expiresAt, nowIso),
        ]);

        console.log(JSON.stringify({ event: "auth.signin", status: "success" }));
        return jsonResponse(
          request,
          {
            message: "Signed in successfully.",
            access_token: rawToken,
            user: {
              id: user.id,
              full_name: user.full_name,
              email: user.email,
              role: user.role,
              email_verified: Boolean(user.email_verified),
              created_at: user.created_at,
            },
          },
          200,
          { "Set-Cookie": buildSessionCookie(rawToken) }
        );
      }

      // Sign out
      if (method === "POST" && path === "/api/v1/auth/signout") {
        const rawToken = extractToken(request);
        if (rawToken) {
          const tokenHash = await sha256Hex(rawToken);
          await env.DB.prepare("UPDATE sessions SET revoked_at = ? WHERE token_hash = ?")
            .bind(new Date().toISOString(), tokenHash)
            .run();
        }
        return jsonResponse(request, { message: "Signed out." }, 200, { "Set-Cookie": buildSessionCookie("", true) });
      }

      // Current user
      if (method === "GET" && path === "/api/v1/auth/me") {
        const auth = await requireAuth(request, env);
        if (!auth) return jsonResponse(request, { detail: "Authentication required." }, 401);
        return jsonResponse(request, {
          id: auth.id,
          full_name: auth.full_name,
          email: auth.email,
          role: auth.role,
          email_verified: Boolean(auth.email_verified),
          created_at: auth.created_at,
        });
      }

      // Forgot password (honest disclosure: email sending provider not yet bound)
      if (method === "POST" && path === "/api/v1/auth/forgot-password") {
        return jsonResponse(request, {
          message:
            "Automated recovery email delivery requires configuring an email provider (e.g. Resend / Cloudflare Email Service) on this Worker. Keep your password safe or ask the site owner to bind an email sender.",
        });
      }

      // Delete account
      if (method === "DELETE" && path === "/api/v1/auth/account") {
        const auth = await requireAuth(request, env);
        if (!auth) return jsonResponse(request, { detail: "Authentication required." }, 401);
        await env.DB.batch([
          env.DB.prepare("DELETE FROM sessions WHERE user_id = ?").bind(auth.id),
          env.DB.prepare("DELETE FROM student_workspaces WHERE user_id = ?").bind(auth.id),
          env.DB.prepare("DELETE FROM users WHERE id = ?").bind(auth.id),
        ]);
        return jsonResponse(request, { message: "Cloud account permanently deleted." }, 200, { "Set-Cookie": buildSessionCookie("", true) });
      }

      // GET /sync/state
      if (method === "GET" && path === "/api/v1/sync/state") {
        const auth = await requireAuth(request, env);
        if (!auth) return jsonResponse(request, { detail: "Authentication required." }, 401);
        const row = await env.DB.prepare(
          "SELECT workspace_json, updated_at FROM student_workspaces WHERE user_id = ?"
        ).bind(auth.id).first();
        if (!row) {
          return jsonResponse(request, { exists: false, workspace_json: {}, updated_at: null });
        }
        let parsedJson = {};
        try { parsedJson = JSON.parse(row.workspace_json || "{}"); } catch { parsedJson = {}; }
        return jsonResponse(request, { exists: true, workspace_json: parsedJson, updated_at: row.updated_at });
      }

      // PUT /sync/state
      if (method === "PUT" && path === "/api/v1/sync/state") {
        const auth = await requireAuth(request, env);
        if (!auth) return jsonResponse(request, { detail: "Authentication required." }, 401);
        const parsed = await readJsonSafe(request);
        if (parsed.error) return jsonResponse(request, { detail: parsed.error }, parsed.status);
        const workspaceJson = parsed.data.workspace_json;
        if (typeof workspaceJson !== "object" || workspaceJson === null) {
          return jsonResponse(request, { detail: "workspace_json must be an object." }, 400);
        }
        const nowIso = new Date().toISOString();
        const serialized = JSON.stringify(workspaceJson);
        await env.DB.prepare(
          `INSERT INTO student_workspaces (user_id, workspace_json, updated_at)
           VALUES (?, ?, ?)
           ON CONFLICT(user_id) DO UPDATE SET workspace_json = excluded.workspace_json, updated_at = excluded.updated_at`
        ).bind(auth.id, serialized, nowIso).run();
        return jsonResponse(request, { synced: true, updated_at: nowIso });
      }

      return jsonResponse(request, { detail: "Not found." }, 404);
    } catch (err) {
      console.error(JSON.stringify({ event: "worker.error", message: String(err?.message || err) }));
      return jsonResponse(request, { detail: "Internal server error." }, 500);
    }
  },
};
