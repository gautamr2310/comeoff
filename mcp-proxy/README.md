# mcp.comeoff.in

Vercel project (Root Directory: `mcp-proxy`) that gives the ComeOff connector its own address:

- `https://mcp.comeoff.in/` and `/mcp` pass MCP requests to the Supabase Edge Function `comeoff-mcp`.
- `/.well-known/oauth-protected-resource` passes to the function's sign-in metadata (it reports `https://mcp.comeoff.in` as the resource).
- `/.well-known/muse-challenge/<token>` holds Meta Muse's domain-verification file (plain text).
