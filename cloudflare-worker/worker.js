// JEE Intelligence — Cloudflare Worker + D1 Cloud Sync & Admin API
// Password hashing: Web Crypto PBKDF2-SHA256 (100,000 iterations, unique 16-byte salt)
// Session tokens: 32-byte CSPRNG, only SHA-256 hash stored in D1.
// Zero secrets hardcoded. All SQL strictly parameterized.
// Admin accounts MUST sign in via /api/v1/auth/admin-signin (used by admin.html).

const PBKDF2_ITERATIONS = 100000;
const SESSION_TTL_MS = 30 * 24 * 60 * 60 * 1000;
const MAX_BODY_BYTES = 2 * 1024 * 1024;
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
  if (origin === "null") {
    return {
      "Access-Control-Allow-Origin": "null",
      "Access-Control-Allow-Methods": "GET, POST, PUT, PATCH, DELETE, OPTIONS",
      "Access-Control-Allow-Headers": "Content-Type, Authorization, X-CSRF-Token",
      "Vary": "Origin",
      "X-Content-Type-Options": "nosniff",
      "X-Frame-Options": "DENY",
      "Referrer-Policy": "strict-origin-when-cross-origin",
    };
  }
  const allowOrigin = isAllowedOrigin(origin) ? origin : "https://thehsiddarth.com";
  return {
    "Access-Control-Allow-Origin": allowOrigin,
    "Access-Control-Allow-Credentials": "true",
    "Access-Control-Allow-Methods": "GET, POST, PUT, PATCH, DELETE, OPTIONS",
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
  return Array.from(new Uint8Array(bytes)).map((b) => b.toString(16).padStart(2, "0")).join("");
}

function fromHex(hex) {
  const out = new Uint8Array(hex.length / 2);
  for (let i = 0; i < out.length; i++) out[i] = parseInt(hex.slice(i * 2, i * 2 + 2), 16);
  return out;
}

function timingSafeEqualBytes(a, b) {
  if (a.byteLength !== b.byteLength) return false;
  if (crypto.subtle && typeof crypto.subtle.timingSafeEqual === "function") return crypto.subtle.timingSafeEqual(a, b);
  let diff = 0;
  for (let i = 0; i < a.byteLength; i++) diff |= a[i] ^ b[i];
  return diff === 0;
}

async function sha256Hex(raw) {
  return toHex(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(raw)));
}

async function hashPassword(password, saltHex = null) {
  const salt = saltHex ? fromHex(saltHex) : crypto.getRandomValues(new Uint8Array(16));
  const key = await crypto.subtle.importKey("raw", new TextEncoder().encode(password), "PBKDF2", false, ["deriveBits"]);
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
  return timingSafeEqualBytes(new TextEncoder().encode(candidate), new TextEncoder().encode(storedHash));
}

function generateSessionToken() {
  return toHex(crypto.getRandomValues(new Uint8Array(32)));
}

function extractToken(request) {
  const auth = request.headers.get("Authorization") || "";
  if (auth.toLowerCase().startsWith("bearer ")) return auth.slice(7).trim();
  const cookie = request.headers.get("Cookie") || "";
  const match = cookie.split(";").map((s) => s.trim()).find((s) => s.startsWith(`${SESSION_COOKIE}=`));
  return match ? decodeURIComponent(match.slice(SESSION_COOKIE.length + 1)) : "";
}

function buildSessionCookie(rawToken, clear = false) {
  if (clear) return `${SESSION_COOKIE}=; HttpOnly; Secure; SameSite=None; Path=/; Max-Age=0`;
  return `${SESSION_COOKIE}=${encodeURIComponent(rawToken)}; HttpOnly; Secure; SameSite=None; Path=/; Max-Age=${Math.floor(SESSION_TTL_MS / 1000)}`;
}

async function readJsonSafe(request) {
  const len = Number(request.headers.get("Content-Length") || 0);
  if (len > MAX_BODY_BYTES) return { error: "Payload too large (max 2 MB).", status: 413 };
  const text = await request.text();
  if (text.length > MAX_BODY_BYTES) return { error: "Payload too large (max 2 MB).", status: 413 };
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

async function requireAdmin(request, env) {
  const auth = await requireAuth(request, env);
  if (!auth) return { error: "Authentication required.", status: 401 };
  if (auth.role !== "admin") return { error: "Administrator access required.", status: 403 };
  return { user: auth };
}

function summarizeWorkspace(rawJson) {
  try {
    const obj = JSON.parse(rawJson || "{}");
    return {
      attempts_count: Array.isArray(obj.attempts) ? obj.attempts.length : 0,
      mistakes_count: Array.isArray(obj.mistakes) ? obj.mistakes.length : 0,
      solutions_count: Array.isArray(obj.solutions) ? obj.solutions.length : 0,
      mentor_messages_count: Array.isArray(obj.mentor) ? obj.mentor.length : 0,
    };
  } catch {
    return { attempts_count: 0, mistakes_count: 0, solutions_count: 0, mentor_messages_count: 0 };
  }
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

      // Student Sign Up (always role='student')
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

        const userId = crypto.randomUUID(), nowIso = new Date().toISOString();
        const pwHash = await hashPassword(password);
        const rawToken = generateSessionToken(), tokenHash = await sha256Hex(rawToken);
        const sessionId = crypto.randomUUID(), expiresAt = new Date(Date.now() + SESSION_TTL_MS).toISOString();
        await env.DB.batch([
          env.DB.prepare("INSERT INTO users (id, full_name, email, password_hash, role, email_verified, created_at, last_login_at) VALUES (?, ?, ?, ?, 'student', 0, ?, ?)").bind(userId, fullName, email, pwHash, nowIso, nowIso),
          env.DB.prepare("INSERT INTO sessions (id, user_id, token_hash, expires_at, created_at) VALUES (?, ?, ?, ?, ?)").bind(sessionId, userId, tokenHash, expiresAt, nowIso),
          env.DB.prepare("INSERT INTO student_workspaces (user_id, workspace_json, updated_at) VALUES (?, '{}', ?)").bind(userId, nowIso),
        ]);
        console.log(JSON.stringify({ event: "auth.signup", status: "success" }));
        return jsonResponse(request, {
          message: "Cloud account created and synced.",
          access_token: rawToken,
          user: { id: userId, full_name: fullName, email, role: "student", email_verified: false, created_at: nowIso },
        }, 201, { "Set-Cookie": buildSessionCookie(rawToken) });
      }

      // Regular Student Sign In (admin accounts MUST use /auth/admin-signin via admin.html)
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
        if (user.role === "admin") {
          console.log(JSON.stringify({ event: "auth.signin", status: "admin_redirect" }));
          return jsonResponse(request, { detail: "Administrator accounts must sign in through admin.html." }, 403);
        }
        const nowIso = new Date().toISOString();
        const rawToken = generateSessionToken(), tokenHash = await sha256Hex(rawToken);
        const sessionId = crypto.randomUUID(), expiresAt = new Date(Date.now() + SESSION_TTL_MS).toISOString();
        await env.DB.batch([
          env.DB.prepare("UPDATE users SET last_login_at = ? WHERE id = ?").bind(nowIso, user.id),
          env.DB.prepare("INSERT INTO sessions (id, user_id, token_hash, expires_at, created_at) VALUES (?, ?, ?, ?, ?)").bind(sessionId, user.id, tokenHash, expiresAt, nowIso),
        ]);
        console.log(JSON.stringify({ event: "auth.signin", status: "success" }));
        return jsonResponse(request, {
          message: "Signed in successfully.",
          access_token: rawToken,
          user: { id: user.id, full_name: user.full_name, email: user.email, role: user.role, email_verified: Boolean(user.email_verified), created_at: user.created_at },
        }, 200, { "Set-Cookie": buildSessionCookie(rawToken) });
      }

      // Dedicated Admin Sign In (used exclusively by admin.html)
      if (method === "POST" && path === "/api/v1/auth/admin-signin") {
        const parsed = await readJsonSafe(request);
        if (parsed.error) return jsonResponse(request, { detail: parsed.error }, parsed.status);
        const email = String(parsed.data.email || "").trim().toLowerCase();
        const password = String(parsed.data.password || "");
        const user = await env.DB.prepare(
          "SELECT id, full_name, email, password_hash, role, email_verified, created_at FROM users WHERE email = ?"
        ).bind(email).first();
        if (!user || !(await verifyPassword(password, user.password_hash))) {
          console.log(JSON.stringify({ event: "auth.admin_signin", status: "failed" }));
          return jsonResponse(request, { detail: "Invalid administrator credentials." }, 401);
        }
        if (user.role !== "admin") {
          console.log(JSON.stringify({ event: "auth.admin_signin", status: "forbidden" }));
          return jsonResponse(request, { detail: "Administrator privileges required." }, 403);
        }
        const nowIso = new Date().toISOString();
        const rawToken = generateSessionToken(), tokenHash = await sha256Hex(rawToken);
        const sessionId = crypto.randomUUID(), expiresAt = new Date(Date.now() + SESSION_TTL_MS).toISOString();
        await env.DB.batch([
          env.DB.prepare("UPDATE users SET last_login_at = ? WHERE id = ?").bind(nowIso, user.id),
          env.DB.prepare("INSERT INTO sessions (id, user_id, token_hash, expires_at, created_at) VALUES (?, ?, ?, ?, ?)").bind(sessionId, user.id, tokenHash, expiresAt, nowIso),
        ]);
        console.log(JSON.stringify({ event: "auth.admin_signin", status: "success" }));
        return jsonResponse(request, {
          message: "Administrator signed in.",
          access_token: rawToken,
          user: { id: user.id, full_name: user.full_name, email: user.email, role: user.role, email_verified: Boolean(user.email_verified), created_at: user.created_at },
        }, 200, { "Set-Cookie": buildSessionCookie(rawToken) });
      }

      // Sign Out
      if (method === "POST" && path === "/api/v1/auth/signout") {
        const rawToken = extractToken(request);
        if (rawToken) {
          await env.DB.prepare("UPDATE sessions SET revoked_at = ? WHERE token_hash = ?")
            .bind(new Date().toISOString(), await sha256Hex(rawToken)).run();
        }
        return jsonResponse(request, { message: "Signed out." }, 200, { "Set-Cookie": buildSessionCookie("", true) });
      }

      // Me
      if (method === "GET" && path === "/api/v1/auth/me") {
        const auth = await requireAuth(request, env);
        if (!auth) return jsonResponse(request, { detail: "Authentication required." }, 401);
        return jsonResponse(request, {
          id: auth.id, full_name: auth.full_name, email: auth.email, role: auth.role,
          email_verified: Boolean(auth.email_verified), created_at: auth.created_at,
        });
      }

      if (method === "POST" && path === "/api/v1/auth/forgot-password") {
        return jsonResponse(request, {
          message: "Automated recovery email delivery requires configuring an email provider (e.g. Resend / Cloudflare Email Service) on this Worker. An administrator can reset your password from admin.html.",
        });
      }

      if (method === "DELETE" && path === "/api/v1/auth/account") {
        const auth = await requireAuth(request, env);
        if (!auth) return jsonResponse(request, { detail: "Authentication required." }, 401);
        if (auth.role === "admin") {
          return jsonResponse(request, { detail: "Admin accounts cannot be self-deleted from the student endpoint." }, 403);
        }
        await env.DB.batch([
          env.DB.prepare("DELETE FROM sessions WHERE user_id = ?").bind(auth.id),
          env.DB.prepare("DELETE FROM student_workspaces WHERE user_id = ?").bind(auth.id),
          env.DB.prepare("DELETE FROM users WHERE id = ?").bind(auth.id),
        ]);
        return jsonResponse(request, { message: "Cloud account permanently deleted." }, 200, { "Set-Cookie": buildSessionCookie("", true) });
      }

      // Student Sync Endpoints
      if (method === "GET" && path === "/api/v1/sync/state") {
        const auth = await requireAuth(request, env);
        if (!auth) return jsonResponse(request, { detail: "Authentication required." }, 401);
        const row = await env.DB.prepare("SELECT workspace_json, updated_at FROM student_workspaces WHERE user_id = ?").bind(auth.id).first();
        if (!row) return jsonResponse(request, { exists: false, workspace_json: {}, updated_at: null });
        let parsedJson = {}; try { parsedJson = JSON.parse(row.workspace_json || "{}"); } catch { parsedJson = {}; }
        return jsonResponse(request, { exists: true, workspace_json: parsedJson, updated_at: row.updated_at });
      }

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
        await env.DB.prepare(
          `INSERT INTO student_workspaces (user_id, workspace_json, updated_at) VALUES (?, ?, ?)
           ON CONFLICT(user_id) DO UPDATE SET workspace_json = excluded.workspace_json, updated_at = excluded.updated_at`
        ).bind(auth.id, JSON.stringify(workspaceJson), nowIso).run();
        return jsonResponse(request, { synced: true, updated_at: nowIso });
      }

      // =====================================================================
      // ADMIN ROUTES — Strict server-side RBAC (requireAdmin) on every call
      // =====================================================================
      if (path.startsWith("/api/v1/admin")) {
        const check = await requireAdmin(request, env);
        if (check.error) return jsonResponse(request, { detail: check.error }, check.status);
        const adminUser = check.user;

        // GET /admin/overview
        if (method === "GET" && path === "/api/v1/admin/overview") {
          const nowIso = new Date().toISOString();
          const uRows = await env.DB.prepare("SELECT role FROM users").all();
          const users = uRows.results || [];
          const activeSess = await env.DB.prepare(
            "SELECT COUNT(*) AS cnt FROM sessions WHERE revoked_at IS NULL AND expires_at > ?"
          ).bind(nowIso).first();
          const wsRows = await env.DB.prepare("SELECT workspace_json FROM student_workspaces").all();
          let attempts = 0, mistakes = 0, solutions = 0;
          for (const r of (wsRows.results || [])) {
            const s = summarizeWorkspace(r.workspace_json);
            attempts += s.attempts_count;
            mistakes += s.mistakes_count;
            solutions += s.solutions_count;
          }
          return jsonResponse(request, {
            total_users: users.length,
            total_students: users.filter((u) => u.role === "student").length,
            total_admins: users.filter((u) => u.role === "admin").length,
            active_sessions: Number(activeSess?.cnt || 0),
            total_attempts: attempts,
            total_mistakes: mistakes,
            total_solutions: solutions,
          });
        }

        // GET /admin/users
        if (method === "GET" && path === "/api/v1/admin/users") {
          const nowIso = new Date().toISOString();
          const rows = await env.DB.prepare(
            `SELECT u.id, u.full_name, u.email, u.role, u.email_verified, u.created_at, u.last_login_at,
                    w.workspace_json, w.updated_at AS workspace_updated_at,
                    (SELECT COUNT(*) FROM sessions s WHERE s.user_id = u.id AND s.revoked_at IS NULL AND s.expires_at > ?) AS active_sessions
               FROM users u
               LEFT JOIN student_workspaces w ON w.user_id = u.id
              ORDER BY u.created_at DESC`
          ).bind(nowIso).all();
          const list = (rows.results || []).map((r) => ({
            id: r.id,
            full_name: r.full_name,
            email: r.email,
            role: r.role,
            email_verified: Boolean(r.email_verified),
            created_at: r.created_at,
            last_login_at: r.last_login_at,
            active_sessions: Number(r.active_sessions || 0),
            workspace_updated_at: r.workspace_updated_at,
            ...summarizeWorkspace(r.workspace_json),
          }));
          return jsonResponse(request, list);
        }

        // POST /admin/users (create any user — student or admin)
        if (method === "POST" && path === "/api/v1/admin/users") {
          const parsed = await readJsonSafe(request);
          if (parsed.error) return jsonResponse(request, { detail: parsed.error }, parsed.status);
          const fullName = String(parsed.data.full_name || "").trim().slice(0, 160);
          const email = String(parsed.data.email || "").trim().toLowerCase();
          const password = String(parsed.data.password || "");
          const role = parsed.data.role === "admin" ? "admin" : "student";
          const emailVerified = parsed.data.email_verified ? 1 : 0;
          if (fullName.length < 2) return jsonResponse(request, { detail: "Full name must be at least 2 characters." }, 400);
          if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) return jsonResponse(request, { detail: "Invalid email address." }, 400);
          if (password.length < 8) return jsonResponse(request, { detail: "Password must be at least 8 characters." }, 400);
          const exists = await env.DB.prepare("SELECT id FROM users WHERE email = ?").bind(email).first();
          if (exists) return jsonResponse(request, { detail: "Email already exists." }, 409);
          const userId = crypto.randomUUID(), nowIso = new Date().toISOString();
          const pwHash = await hashPassword(password);
          await env.DB.batch([
            env.DB.prepare("INSERT INTO users (id, full_name, email, password_hash, role, email_verified, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)").bind(userId, fullName, email, pwHash, role, emailVerified, nowIso),
            env.DB.prepare("INSERT INTO student_workspaces (user_id, workspace_json, updated_at) VALUES (?, '{}', ?)").bind(userId, nowIso),
          ]);
          return jsonResponse(request, { id: userId, full_name: fullName, email, role, email_verified: Boolean(emailVerified), created_at: nowIso }, 201);
        }

        // Match /api/v1/admin/users/:id[/*]
        const m = path.match(/^\/api\/v1\/admin\/users\/([^/]+)(\/.*)?$/);
        if (m) {
          const targetId = decodeURIComponent(m[1]);
          const sub = m[2] || "";

          const target = await env.DB.prepare(
            "SELECT id, full_name, email, role, email_verified, created_at, last_login_at FROM users WHERE id = ?"
          ).bind(targetId).first();
          if (!target) return jsonResponse(request, { detail: "User not found." }, 404);

          // GET /admin/users/:id (full profile + workspace JSON)
          if (method === "GET" && sub === "") {
            const ws = await env.DB.prepare("SELECT workspace_json, updated_at FROM student_workspaces WHERE user_id = ?").bind(targetId).first();
            let parsedWs = {}; try { parsedWs = JSON.parse(ws?.workspace_json || "{}"); } catch { parsedWs = {}; }
            return jsonResponse(request, {
              ...target,
              email_verified: Boolean(target.email_verified),
              workspace_json: parsedWs,
              workspace_updated_at: ws?.updated_at || null,
            });
          }

          // PATCH /admin/users/:id (modify name, email, role, verified, password)
          if (method === "PATCH" && sub === "") {
            const parsed = await readJsonSafe(request);
            if (parsed.error) return jsonResponse(request, { detail: parsed.error }, parsed.status);
            const d = parsed.data;
            const nextName = d.full_name !== undefined ? String(d.full_name).trim().slice(0, 160) : target.full_name;
            const nextEmail = d.email !== undefined ? String(d.email).trim().toLowerCase() : target.email;
            const nextRole = d.role !== undefined ? (d.role === "admin" ? "admin" : "student") : target.role;
            const nextVer = d.email_verified !== undefined ? (d.email_verified ? 1 : 0) : target.email_verified;

            if (targetId === adminUser.id && nextRole !== "admin") {
              return jsonResponse(request, { detail: "You cannot demote your own active admin account." }, 400);
            }
            if (!nextName || nextName.length < 2) return jsonResponse(request, { detail: "Full name must be at least 2 characters." }, 400);
            if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(nextEmail)) return jsonResponse(request, { detail: "Invalid email address." }, 400);
            if (nextEmail !== target.email) {
              const dup = await env.DB.prepare("SELECT id FROM users WHERE email = ? AND id != ?").bind(nextEmail, targetId).first();
              if (dup) return jsonResponse(request, { detail: "Another user already uses that email." }, 409);
            }

            const statements = [
              env.DB.prepare("UPDATE users SET full_name = ?, email = ?, role = ?, email_verified = ? WHERE id = ?")
                .bind(nextName, nextEmail, nextRole, nextVer, targetId),
            ];
            let passwordChanged = false;
            if (typeof d.new_password === "string" && d.new_password.length > 0) {
              if (d.new_password.length < 8) return jsonResponse(request, { detail: "New password must be at least 8 characters." }, 400);
              const pwHash = await hashPassword(d.new_password);
              statements.push(env.DB.prepare("UPDATE users SET password_hash = ? WHERE id = ?").bind(pwHash, targetId));
              statements.push(env.DB.prepare("UPDATE sessions SET revoked_at = ? WHERE user_id = ? AND revoked_at IS NULL").bind(new Date().toISOString(), targetId));
              passwordChanged = true;
            }
            await env.DB.batch(statements);
            console.log(JSON.stringify({ event: "admin.user_updated", admin_id: adminUser.id, target_id: targetId, password_changed: passwordChanged }));
            return jsonResponse(request, {
              id: targetId, full_name: nextName, email: nextEmail, role: nextRole,
              email_verified: Boolean(nextVer), password_changed: passwordChanged,
            });
          }

          // PUT /admin/users/:id/workspace (overwrite/edit any user's full study data)
          if (method === "PUT" && sub === "/workspace") {
            const parsed = await readJsonSafe(request);
            if (parsed.error) return jsonResponse(request, { detail: parsed.error }, parsed.status);
            if (typeof parsed.data.workspace_json !== "object" || parsed.data.workspace_json === null) {
              return jsonResponse(request, { detail: "workspace_json must be a JSON object." }, 400);
            }
            const nowIso = new Date().toISOString();
            await env.DB.prepare(
              `INSERT INTO student_workspaces (user_id, workspace_json, updated_at) VALUES (?, ?, ?)
               ON CONFLICT(user_id) DO UPDATE SET workspace_json = excluded.workspace_json, updated_at = excluded.updated_at`
            ).bind(targetId, JSON.stringify(parsed.data.workspace_json), nowIso).run();
            console.log(JSON.stringify({ event: "admin.workspace_updated", admin_id: adminUser.id, target_id: targetId }));
            return jsonResponse(request, { updated: true, updated_at: nowIso });
          }

          // POST /admin/users/:id/revoke-sessions
          if (method === "POST" && sub === "/revoke-sessions") {
            await env.DB.prepare("UPDATE sessions SET revoked_at = ? WHERE user_id = ? AND revoked_at IS NULL")
              .bind(new Date().toISOString(), targetId).run();
            console.log(JSON.stringify({ event: "admin.sessions_revoked", admin_id: adminUser.id, target_id: targetId }));
            return jsonResponse(request, { revoked: true });
          }

          // DELETE /admin/users/:id
          if (method === "DELETE" && sub === "") {
            if (targetId === adminUser.id) {
              return jsonResponse(request, { detail: "You cannot delete your own active admin account." }, 400);
            }
            await env.DB.batch([
              env.DB.prepare("DELETE FROM sessions WHERE user_id = ?").bind(targetId),
              env.DB.prepare("DELETE FROM student_workspaces WHERE user_id = ?").bind(targetId),
              env.DB.prepare("DELETE FROM users WHERE id = ?").bind(targetId),
            ]);
            console.log(JSON.stringify({ event: "admin.user_deleted", admin_id: adminUser.id, target_id: targetId }));
            return jsonResponse(request, { deleted: true });
          }
        }

        return jsonResponse(request, { detail: "Admin endpoint not found." }, 404);
      }

      return jsonResponse(request, { detail: "Not found." }, 404);
    } catch (err) {
      console.error(JSON.stringify({ event: "worker.error", message: String(err?.message || err) }));
      return jsonResponse(request, { detail: "Internal server error." }, 500);
    }
  },
};
