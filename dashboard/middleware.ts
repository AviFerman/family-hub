import { NextResponse, type NextRequest } from "next/server";

/** No session cookie → login page. The API still validates the cookie on every request. */
export function middleware(req: NextRequest) {
  if (req.cookies.has("fh_session")) return NextResponse.next();
  if (req.nextUrl.pathname.startsWith("/api/")) {
    return NextResponse.json({ detail: "not authenticated" }, { status: 401 });
  }
  const url = req.nextUrl.clone();
  url.pathname = "/login";
  url.search = "";
  return NextResponse.redirect(url);
}

export const config = {
  matcher: ["/((?!login|api/auth/|_next/|favicon|.*\\.(?:png|svg|ico|woff2?)$).*)"],
};
