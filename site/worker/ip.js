// IP real del visitante. Directo a Cloudflare: cf-connecting-ip. A través del
// puente de Hostinger (hostinger/puente.php, ver docs/hostinger.md) Cloudflare ve la
// IP del servidor de Hostinger, así que el puente manda la del visitante en
// x-padeldb-ip firmada con x-padeldb-puente (= secreto PUENTE_SECRETO del Worker).
// Sin el secreto correcto esa cabecera se ignora: nadie puede falsear su IP.
import { claveValida } from './adhoc.js';

export async function ipCliente(request, env) {
  const firma = request.headers.get('x-padeldb-puente');
  if (firma && env?.PUENTE_SECRETO && (await claveValida(firma, env.PUENTE_SECRETO))) {
    return request.headers.get('x-padeldb-ip') || '';
  }
  return request.headers.get('cf-connecting-ip') || '';
}
