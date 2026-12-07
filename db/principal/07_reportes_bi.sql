-- =====================================================================
-- 07: modulo de reportes (PDF y Excel) y permisos asociados
-- Idempotente. Los endpoints /api/bi/* no usan permisos de rol: se
-- autentican con la clave BI_API_KEY (solo lectura, datos agregados).
-- =====================================================================
BEGIN;

INSERT INTO modulo (nombre, ruta, descripcion) VALUES
    ('reportes', '/api/reportes', 'Generacion de reportes en PDF y Excel con envio por correo')
ON CONFLICT (nombre) DO NOTHING;

-- admin: todo (acceso implicito, se registra por coherencia)
INSERT INTO modulo_rol (rol_id, modulo_id, puede_leer, puede_crear, puede_editar, puede_eliminar)
SELECT r.id, m.id, TRUE, TRUE, TRUE, TRUE
FROM rol r CROSS JOIN modulo m
WHERE r.nombre = 'admin' AND m.nombre = 'reportes'
ON CONFLICT (rol_id, modulo_id) DO NOTHING;

-- operador, vivero y consulta: pueden descargar reportes
-- (puede_crear permite ademas enviarlos por correo)
INSERT INTO modulo_rol (rol_id, modulo_id, puede_leer, puede_crear)
SELECT r.id, m.id, TRUE, r.nombre IN ('operador', 'vivero')
FROM rol r CROSS JOIN modulo m
WHERE r.nombre IN ('operador', 'vivero', 'consulta') AND m.nombre = 'reportes'
ON CONFLICT (rol_id, modulo_id) DO NOTHING;

COMMIT;
