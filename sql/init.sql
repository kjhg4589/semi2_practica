-- MySQL 8.0 star schema (dimensiones + hechos)
-- Nota: se usan columnas GENERATED (STORED) para totales.

SET NAMES utf8mb4;
SET FOREIGN_KEY_CHECKS = 0;

DROP TABLE IF EXISTS fac_ventas;
DROP TABLE IF EXISTS fac_compras;

DROP TABLE IF EXISTS dim_vendedor;
DROP TABLE IF EXISTS dim_cliente;
DROP TABLE IF EXISTS dim_proveedor;
DROP TABLE IF EXISTS dim_sucursal;
DROP TABLE IF EXISTS dim_producto;
DROP TABLE IF EXISTS dim_fecha;

DROP TABLE IF EXISTS etl_errores;

SET FOREIGN_KEY_CHECKS = 1;

CREATE TABLE dim_fecha (
  id_fecha   INT PRIMARY KEY,         
  anio       INT NOT NULL,
  nombre_mes VARCHAR(20),
  trimestre  VARCHAR(20),
  dia        VARCHAR(20),
  mes        INT NOT NULL,
  fecha      DATE NOT NULL,
  UNIQUE KEY uq_fecha (fecha)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE dim_producto (
  CodProducto    VARCHAR(50) PRIMARY KEY,
  NombreProducto VARCHAR(200),
  MarcaProducto  VARCHAR(100),
  Categoria      VARCHAR(100)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE dim_sucursal (
  CodSucursal    VARCHAR(50) PRIMARY KEY,
  NombreSucursal VARCHAR(200),
  Region         VARCHAR(100),
  Departamento   VARCHAR(100)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE dim_cliente (
  CodCliente     VARCHAR(50) PRIMARY KEY,
  NombreCliente  VARCHAR(200),
  TipoCliente    VARCHAR(100)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE dim_vendedor (
  CodVendedor    VARCHAR(50) PRIMARY KEY,
  NombreVendedor VARCHAR(200)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE dim_proveedor (
  CodProveedor    VARCHAR(50) PRIMARY KEY,
  NombreProveedor VARCHAR(200)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE fac_ventas (
  id_venta       BIGINT AUTO_INCREMENT PRIMARY KEY,
  id_fecha       INT NOT NULL,
  CodProducto    VARCHAR(50) NOT NULL,
  CodSucursal    VARCHAR(50) NOT NULL,
  CodCliente     VARCHAR(50) NOT NULL,
  CodVendedor    VARCHAR(50) NOT NULL,
  unidades       INT NOT NULL,
  precioUnitario DECIMAL(10,2) NOT NULL,
  total_venta    DECIMAL(12,2) GENERATED ALWAYS AS (unidades * precioUnitario) STORED,
  KEY idx_fecha (id_fecha),
  KEY idx_producto (CodProducto),
  KEY idx_sucursal (CodSucursal),
  KEY idx_cliente (CodCliente),
  KEY idx_vendedor (CodVendedor),
  CONSTRAINT fk_ventas_fecha     FOREIGN KEY (id_fecha)    REFERENCES dim_fecha(id_fecha),
  CONSTRAINT fk_ventas_producto  FOREIGN KEY (CodProducto) REFERENCES dim_producto(CodProducto),
  CONSTRAINT fk_ventas_sucursal  FOREIGN KEY (CodSucursal) REFERENCES dim_sucursal(CodSucursal),
  CONSTRAINT fk_ventas_cliente   FOREIGN KEY (CodCliente)  REFERENCES dim_cliente(CodCliente),
  CONSTRAINT fk_ventas_vendedor  FOREIGN KEY (CodVendedor) REFERENCES dim_vendedor(CodVendedor)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE fac_compras (
  id_compra      BIGINT AUTO_INCREMENT PRIMARY KEY,
  id_fecha       INT NOT NULL,
  CodProducto    VARCHAR(50) NOT NULL,
  CodSucursal    VARCHAR(50) NOT NULL,
  CodProveedor   VARCHAR(50) NOT NULL,
  unidades       INT NOT NULL,
  costoUnitario  DECIMAL(10,2) NOT NULL,
  total_compra   DECIMAL(12,2) GENERATED ALWAYS AS (unidades * costoUnitario) STORED,
  KEY idx_fecha (id_fecha),
  KEY idx_producto (CodProducto),
  KEY idx_sucursal (CodSucursal),
  KEY idx_proveedor (CodProveedor),
  CONSTRAINT fk_compras_fecha     FOREIGN KEY (id_fecha)    REFERENCES dim_fecha(id_fecha),
  CONSTRAINT fk_compras_producto  FOREIGN KEY (CodProducto) REFERENCES dim_producto(CodProducto),
  CONSTRAINT fk_compras_sucursal  FOREIGN KEY (CodSucursal) REFERENCES dim_sucursal(CodSucursal),
  CONSTRAINT fk_compras_proveedor FOREIGN KEY (CodProveedor) REFERENCES dim_proveedor(CodProveedor)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE etl_errores (
    id_error INT AUTO_INCREMENT PRIMARY KEY,
    proceso VARCHAR(50),              -- ventas | compras | fechas
    archivo VARCHAR(100),              -- ventas.csv
    fila INT,                          -- número de fila en el CSV
    columna VARCHAR(50),               -- fecha, año, precio, etc.
    valor_original VARCHAR(255),       -- Z018
    descripcion_error VARCHAR(255),    -- Año no numérico
    fecha_error TIMESTAMP DEFAULT CURRENT_TIMESTAMP
)ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
