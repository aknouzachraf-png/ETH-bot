import { NextResponse } from "next/server";
import crypto from "crypto";

const SECRET = process.env.SESSION_SECRET || "fallback-secret";
const USERNAME = process.env.AUTH_USERNAME || "admin";
const PASSWORD = process.env.AUTH_PASSWORD || "admin123";

function createToken(username: string): string {
  const payload = JSON.stringify({ user: username, exp: Date.now() + 7 * 24 * 60 * 60 * 1000 });
  const hmac = crypto.createHmac("sha256", SECRET).update(payload).digest("hex");
  const encoded = Buffer.from(payload).toString("base64url");
  return `${encoded}.${hmac}`;
}

export async function POST(request: Request) {
  try {
    const body = await request.json();
    const { username, password } = body;

    if (!username || !password) {
      return NextResponse.json({ error: "Missing credentials" }, { status: 400 });
    }

    // Constant-time comparison to prevent timing attacks
    const userMatch =
      username.length === USERNAME.length &&
      crypto.timingSafeEqual(Buffer.from(username), Buffer.from(USERNAME));
    const passMatch =
      password.length === PASSWORD.length &&
      crypto.timingSafeEqual(Buffer.from(password), Buffer.from(PASSWORD));

    if (!userMatch || !passMatch) {
      return NextResponse.json({ error: "Invalid credentials" }, { status: 401 });
    }

    const token = createToken(username);

    const response = NextResponse.json({ success: true });
    response.cookies.set("session", token, {
      httpOnly: true,
      secure: process.env.NODE_ENV === "production",
      sameSite: "lax",
      path: "/",
      maxAge: 7 * 24 * 60 * 60, // 7 days
    });

    return response;
  } catch {
    return NextResponse.json({ error: "Invalid request" }, { status: 400 });
  }
}
