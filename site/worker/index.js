// Punto de entrada del Worker padel-db (Cloudflare Workers con assets
// estáticos, ver wrangler.jsonc). La web es dist/ tal cual; el único código
// que corre en el borde es /api/adhoc, /api/porra («Gánale al modelo», worker/porra.js) y /api/fantasy (worker/fantasy.js).
import { atenderGet, atenderPost } from './adhoc.js';
import { atenderPorra } from './porra.js';
import { atenderFantasy } from './fantasy.js';

export default {
  async fetch(request, env, ctx) {
    const url = new URL(request.url);
    const { pathname } = url;
    // api.padeldb.es es solo la puerta del puente de Hostinger (docs/hostinger.md): la web vive en padeldb.es.
    if (url.hostname.startsWith('api.') && !pathname.startsWith('/api/')) {
      return Response.redirect(`https://${url.hostname.slice(4)}${pathname}${url.search}`, 301);
    }
    if (pathname === '/api/fantasy' || pathname.startsWith('/api/fantasy/')) return atenderFantasy(request, env, ctx);
    if (pathname === '/api/porra' || pathname.startsWith('/api/porra/')) return atenderPorra(request, env, ctx);
    if (pathname === '/api/adhoc' || pathname === '/api/adhoc/') {
      if (request.method === 'POST') return atenderPost(request, env);
      if (request.method === 'GET') return atenderGet(request, env);
      return new Response('Método no permitido', { status: 405, headers: { allow: 'GET, POST' } });
    }
    return env.ASSETS.fetch(request);
  },
};
