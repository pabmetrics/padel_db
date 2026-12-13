# Web en Hostinger, juego en Cloudflare

## Por qué

Cuando hay fútbol, los operadores españoles bloquean IPs compartidas de Cloudflare por orden judicial de LaLiga. padeldb.es (188.114.96.5 y 188.114.97.5) cae en esos bloqueos y la web deja de cargar. Para comprobar si hay bloqueo en un momento dado: hayahora.futbol.

Hostinger sirve desde IPs propias, así que:

- **La web estática** (todo `site/dist`) se sirve desde Hostinger.
- **`/api/*`** (porra, Fantasy, adhoc) sigue en el Worker de Cloudflare, con KV y D1. El navegador llama a `padeldb.es/api/…` en Hostinger, y `hostinger/puente.php` reenvía la petición al Worker (`api.padeldb.es`) servidor a servidor. Entre los dos servidores no hay operador español, así que no hay bloqueo.

```
navegador ──► padeldb.es (Hostinger) ──► páginas y JSON estáticos
                     └── /api/* ──► puente.php ──► api.padeldb.es (Worker + KV + D1)
```

## Piezas

- **`.github/workflows/deploy_hostinger.yml`**: construye la web y la sube por FTPS de forma incremental.
  - Corre en cada push a main y al acabar los workflows que publican datos.
  - Sin secretos, no hace nada.
- **`site/hostinger/puente.php`**: el puente.
  - Solo deja pasar `/api/*` y los métodos GET, HEAD, POST y OPTIONS.
  - Reenvía solo las cabeceras necesarias, más la IP del visitante (`x-padeldb-ip`) y la firma (`x-padeldb-puente`).
- **`site/hostinger/htaccess`**: se sube como `.htaccess`.
  - Fuerza https y quita el www.
  - Manda `/api/*` al puente y bloquea `puente-config.php`.
  - Pone las cabeceras de caché.
- **`puente-config.php`**: lo genera el despliegue a partir de los secretos. No está en el repo.
- **`site/worker/ip.js`**: el Worker usa `x-padeldb-ip` solo si la firma coincide con su secreto `PUENTE_SECRETO`; si no, usa `cf-connecting-ip`. Así los límites por IP de la porra siguen funcionando.
- **El Worker en `api.padeldb.es`**: fuera de `/api/` redirige a padeldb.es, para no duplicar la web.
- **Analítica**: en Hostinger, Cloudflare ya no inyecta el script. Si existe la variable `CF_BEACON_TOKEN`, el build añade el script de Cloudflare Web Analytics.

## Puesta en marcha (en orden)

1. **Secreto compartido.** Inventa una clave larga (por ejemplo `openssl rand -hex 32`). Se usa en los pasos 2 y 5.
2. **Cloudflare → Workers → padel-db → Settings.**
   - En *Variables and Secrets*, añade el secreto `PUENTE_SECRETO`.
   - En *Domains & Routes*, añade el dominio propio `api.padeldb.es`.
3. **Hostinger: añadir el sitio.** Añade padeldb.es como sitio web, con un dominio externo y sin transferirlo, y desactiva la CDN de Hostinger para ese sitio.
4. **Hostinger → Archivos → Cuentas FTP.** Crea una cuenta para el sitio y apunta su servidor (la IP), usuario y contraseña. Si la carpeta raíz de esa cuenta no es directamente `public_html`, apunta qué carpeta es.
5. **GitHub → padel_db → Settings → Secrets and variables → Actions.**
   - Secretos: `HOSTINGER_FTP_SERVER`, `HOSTINGER_FTP_USER`, `HOSTINGER_FTP_PASSWORD` y `PUENTE_SECRETO` (el mismo del paso 2).
   - Variables, solo si hacen falta:
     - `HOSTINGER_DIR`: por ejemplo `public_html/`, si la cuenta FTP empieza en la carpeta de usuario.
     - `PUENTE_DESTINO`: si no es `https://api.padeldb.es`.
     - `CF_BEACON_TOKEN`: Cloudflare → Web Analytics → padeldb.es → configuración manual → token.
6. **Primera subida.** En GitHub → Actions → deploy_hostinger → *Run workflow*. Antes de tocar el DNS, comprueba la web contra la IP de Hostinger.
7. **DNS (Cloudflare → padeldb.es → DNS).** Hazlo cuando no haya partido.
   1. Quita el dominio propio `padeldb.es` del Worker (Domains & Routes), pero no `api.padeldb.es`.
   2. Crea el registro `A @` → IP de Hostinger, con el **proxy desactivado (nube gris)**.
   3. Crea `CNAME www` → `padeldb.es`, también con la nube gris.
   4. No toques MX ni TXT: el correo hola@ sigue igual.
8. **SSL en Hostinger.** Activa el certificado gratuito para padeldb.es. Hostinger lo emite cuando el DNS ya apunta a su IP.

## Volver atrás

1. Borra los registros `A @` y `www` de Hostinger.
2. Vuelve a añadir `padeldb.es` como dominio propio del Worker.

En unos minutos todo vuelve a servirse desde Cloudflare. `deploy_hostinger` puede seguir corriendo sin hacer daño.

## Pendiente tras el cambio

- `ingest/webanalytics/cloudflare.py` lee las visitas por zona (dataset RUM). Con el script manual, las visitas quedan ligadas al sitio de Web Analytics. Revisar si la consulta sigue devolviendo datos y, si no, filtrar por `siteTag`.
- La primera subida tarda más porque lo sube todo. A partir de ahí, solo sube lo que cambia.
