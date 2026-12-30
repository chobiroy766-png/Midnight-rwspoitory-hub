export interface Env {
  BACKEND: KVNamespace;
  PROXY_SECRET: string;
}

const HOP_BY_HOP = ['connection', 'keep-alive', 'transfer-encoding', 'upgrade', 'host', 'cf-connecting-ip', 'x-forwarded-for'];

function offline(message: string, status = 503): Response {
  return new Response(JSON.stringify({ error: { code: 'bot_offline', message } }), {
    status,
    headers: { 'Content-Type': 'application/json', 'Cache-Control': 'no-store' },
  });
}

export async function proxy(context: EventContext<Env, string, unknown>): Promise<Response> {
  const { request, env } = context;
  const backend = await env.BACKEND.get('backend_url');
  if (!backend) return offline('The bot is offline right now. Try again in a minute.');

  const incoming = new URL(request.url);
  const target = backend.replace(/\/$/, '') + incoming.pathname + incoming.search;

  const headers = new Headers(request.headers);
  for (const h of HOP_BY_HOP) headers.delete(h);
  headers.set('X-Aether-Proxy', env.PROXY_SECRET);
  headers.set('X-Forwarded-Host', incoming.host);
  headers.set('X-Forwarded-Proto', 'https');

  let response: Response;
  try {
    response = await fetch(target, {
      method: request.method,
      headers,
      body: ['GET', 'HEAD'].includes(request.method) ? undefined : request.body,
      redirect: 'manual',
    });
  } catch {
    return offline('The bot is not reachable right now. It may be restarting, try again in a minute.');
  }
  if (response.status === 530 || response.status === 502 || response.status === 1033) {
    return offline('The bot is not reachable right now. It may be restarting, try again in a minute.');
  }

  const out = new Response(response.body, response);
  out.headers.set('Cache-Control', out.headers.get('Cache-Control') ?? 'no-store');
  return out;
}
