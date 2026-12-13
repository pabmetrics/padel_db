<?php
// Puente de /api/* hacia el Worker de Cloudflare (docs/hostinger.md).
//
// La web estática vive en Hostinger para esquivar los bloqueos de IPs de Cloudflare
// que hacen los operadores españoles durante el fútbol. La porra y el Fantasy siguen
// en el Worker: el navegador llama a padeldb.es/api/… (Hostinger) y este script
// reenvía la petición servidor a servidor, donde no hay bloqueo.
//
// puente-config.php lo escribe el despliegue a partir de los secretos de GitHub:
//   <?php return ['destino' => 'https://api.padeldb.es', 'secreto' => '…'];
// Nunca va en el repo.

function salir($estado, $error) {
    http_response_code($estado);
    header('content-type: application/json; charset=utf-8');
    header('cache-control: no-store');
    echo json_encode(['error' => $error]);
    exit;
}

$cfg = @include __DIR__ . '/puente-config.php';
if (!is_array($cfg) || empty($cfg['destino']) || empty($cfg['secreto'])) salir(503, 'Puente sin configurar');

$ruta = $_SERVER['REQUEST_URI'] ?? '';
if (!preg_match('#^/api(/|$|\?)#', $ruta)) salir(404, 'No encontrado');

$metodo = $_SERVER['REQUEST_METHOD'] ?? 'GET';
if (!in_array($metodo, ['GET', 'HEAD', 'POST', 'OPTIONS'], true)) salir(405, 'Método no permitido');

$cuerpo = '';
if ($metodo === 'POST') {
    $cuerpo = file_get_contents('php://input', false, null, 0, 262145);
    if (strlen($cuerpo) > 262144) salir(413, 'Demasiado grande');
}

// Solo pasan las cabeceras que usan los endpoints; las de firma las pone el puente.
$entrada = function_exists('getallheaders') ? array_change_key_case(getallheaders(), CASE_LOWER) : [];
$cabeceras = [];
foreach (['content-type', 'accept', 'user-agent', 'x-codigo', 'x-adhoc-key'] as $nombre) {
    if (isset($entrada[$nombre]) && $entrada[$nombre] !== '') $cabeceras[] = $nombre . ': ' . $entrada[$nombre];
}
$cabeceras[] = 'x-padeldb-ip: ' . ($_SERVER['REMOTE_ADDR'] ?? '');
$cabeceras[] = 'x-padeldb-puente: ' . $cfg['secreto'];

$respuesta_cab = [];
$ch = curl_init(rtrim($cfg['destino'], '/') . $ruta);
curl_setopt_array($ch, [
    CURLOPT_CUSTOMREQUEST => $metodo,
    CURLOPT_NOBODY => $metodo === 'HEAD',
    CURLOPT_HTTPHEADER => $cabeceras,
    CURLOPT_RETURNTRANSFER => true,
    CURLOPT_FOLLOWLOCATION => false,
    CURLOPT_CONNECTTIMEOUT => 5,
    CURLOPT_TIMEOUT => 20,
    CURLOPT_HEADERFUNCTION => function ($ch, $linea) use (&$respuesta_cab) {
        $partes = explode(':', $linea, 2);
        if (count($partes) === 2) $respuesta_cab[strtolower(trim($partes[0]))] = trim($partes[1]);
        return strlen($linea);
    },
]);
if ($metodo === 'POST') curl_setopt($ch, CURLOPT_POSTFIELDS, $cuerpo);

$salida = curl_exec($ch);
if ($salida === false) salir(502, 'El juego no responde ahora mismo, prueba en un rato');
$estado = curl_getinfo($ch, CURLINFO_RESPONSE_CODE);
curl_close($ch);

http_response_code($estado);
foreach (['content-type', 'cache-control', 'retry-after', 'allow', 'location'] as $nombre) {
    if (isset($respuesta_cab[$nombre])) header($nombre . ': ' . $respuesta_cab[$nombre]);
}
echo $salida;
