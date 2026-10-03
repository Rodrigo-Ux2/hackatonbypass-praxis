-- Vistas que necesita el módulo de precios y descuentos (backend/precios) para trabajar con el rol
-- de solo lectura. Corre después de 01_cargar_kit.sh. No exponen nombres de clientes ni vendedores.
-- Las consultas del módulo filtran por la fecha de corte que reciben como parámetro (reloj simulado).
SET search_path TO centinela;

CREATE OR REPLACE VIEW v_productos AS SELECT sku, nombre, linea, proveedor_id, clase_abc FROM productos;
CREATE OR REPLACE VIEW v_costos_proveedor AS SELECT sku, proveedor_id, fecha_vigencia, costo_unitario FROM costos_proveedor;
CREATE OR REPLACE VIEW v_lista_precios AS SELECT sku, fecha_vigencia, precio_lista FROM lista_precios;
CREATE OR REPLACE VIEW v_vendedores AS SELECT vendedor_id, region FROM vendedores;
CREATE OR REPLACE VIEW v_topes_descuento AS SELECT segmento, tope_descuento_pct FROM ref_topes_descuento;
CREATE OR REPLACE VIEW v_margen_minimo_linea AS SELECT linea, margen_minimo_pct FROM ref_margen_minimo_linea;

GRANT SELECT ON v_productos, v_costos_proveedor, v_lista_precios, v_vendedores, v_topes_descuento,
                v_margen_minimo_linea TO centinela_ro;
