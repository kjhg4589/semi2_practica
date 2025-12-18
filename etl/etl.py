import os
import time
import pandas as pd
import mysql.connector
from mysql.connector import errorcode
from datetime import datetime

MONTHS_ES = {
    1: "Enero", 2: "Febrero", 3: "Marzo", 4: "Abril",
    5: "Mayo", 6: "Junio", 7: "Julio", 8: "Agosto",
    9: "Septiembre", 10: "Octubre", 11: "Noviembre", 12: "Diciembre"
}
DAYS_ES = {
    0: "Lunes", 1: "Martes", 2: "Miércoles", 3: "Jueves",
    4: "Viernes", 5: "Sábado", 6: "Domingo"
}

def insert_etl_errors(cur, error_rows, batch_size: int = 1000):
    """
    error_rows: lista de dicts con keys:
      proceso, archivo, fila, columna, valor_original, descripcion_error
    """
    if not error_rows:
        return 0

    sql = """
    INSERT INTO etl_errores (proceso, archivo, fila, columna, valor_original, descripcion_error)
    VALUES (%s, %s, %s, %s, %s, %s)
    """
    data = [
        (e["proceso"], e["archivo"], e["fila"], e["columna"], e["valor_original"], e["descripcion_error"])
        for e in error_rows
    ]

    inserted = 0
    for start in range(0, len(data), batch_size):
        chunk = data[start:start+batch_size]
        cur.executemany(sql, chunk)
        inserted += cur.rowcount
    return inserted

def collect_date_errors(df, dt_col: str, raw_col: str, proceso: str, archivo: str, descripcion: str):
    """
    Asume que df trae una columna auxiliar __fila (numero de fila del CSV)
    Retorna lista de errores para filas donde dt_col es NaT.
    """
    bad = df[df[dt_col].isna()]
    errs = []
    for _, r in bad.iterrows():
        val = "" if pd.isna(r.get(raw_col)) else str(r.get(raw_col))
        errs.append({
            "proceso": proceso,
            "archivo": archivo,
            "fila": int(r["__fila"]),
            "columna": raw_col,
            "valor_original": val[:255],
            "descripcion_error": descripcion[:255],
        })
    return errs

def collect_missing_code_errors(df, code_col: str, proceso: str, archivo: str, descripcion: str):
    bad = df[df[code_col].isna() | (df[code_col].astype(str).str.strip() == "")]
    errs = []
    for _, r in bad.iterrows():
        val = "" if pd.isna(r.get(code_col)) else str(r.get(code_col))
        errs.append({
            "proceso": proceso,
            "archivo": archivo,
            "fila": int(r["__fila"]),
            "columna": code_col,
            "valor_original": val[:255],
            "descripcion_error": descripcion[:255],
        })
    return errs

def quarter_name(m: int) -> str:
    q = (m - 1)//3 + 1
    return f"Q{q}"

def yyyymmdd_id(d: datetime) -> int:
    return int(d.strftime("%Y%m%d"))

def connect_mysql(retries: int = 30, sleep_s: int = 2):
    cfg = dict(
        host=os.getenv("MYSQL_HOST", "localhost"),
        port=int(os.getenv("MYSQL_PORT", "3306")),
        user=os.getenv("MYSQL_USER", "etl"),
        password=os.getenv("MYSQL_PASSWORD", "etlpass"),
        database=os.getenv("MYSQL_DB", "dw_bi"),
        autocommit=False,
    )
    for i in range(retries):
        try:
            conn = mysql.connector.connect(**cfg)
            return conn
        except mysql.connector.Error as e:
            print(f"[wait_mysql] intento {i+1}/{retries} fallo: {e}")
            time.sleep(sleep_s)
    raise RuntimeError("No fue posible conectar a MySQL (se agotaron reintentos).")

def upsert_dim(cursor, table: str, key_cols, rows, update_cols=None, batch_size: int = 1000):
    """
    Inserta en dimensión con upsert.
    - key_cols: columnas que forman PK/UK (en este esquema es 1 col PK)
    - update_cols: columnas a actualizar si ya existe (si None, actualiza todas excepto key)
    """
    if not rows:
        return 0
    cols = list(rows[0].keys())
    if update_cols is None:
        update_cols = [c for c in cols if c not in key_cols]
    insert_cols_sql = ", ".join(f"`{c}`" for c in cols)
    values_sql = ", ".join(["%s"] * len(cols))
    update_sql = ", ".join([f"`{c}`=VALUES(`{c}`)" for c in update_cols]) if update_cols else "`{}`=`{}`".format(key_cols[0], key_cols[0])

    sql = f"INSERT INTO `{table}` ({insert_cols_sql}) VALUES ({values_sql}) ON DUPLICATE KEY UPDATE {update_sql}"
    data = [tuple(r[c] for c in cols) for r in rows]

    affected = 0
    for start in range(0, len(data), batch_size):
        chunk = data[start:start+batch_size]
        cursor.executemany(sql, chunk)
        affected += cursor.rowcount
    return affected

def insert_fact(cursor, table: str, cols, data_tuples, batch_size: int = 2000):
    if not data_tuples:
        return 0
    cols_sql = ", ".join(f"`{c}`" for c in cols)
    values_sql = ", ".join(["%s"] * len(cols))
    sql = f"INSERT INTO `{table}` ({cols_sql}) VALUES ({values_sql})"
    inserted = 0
    for start in range(0, len(data_tuples), batch_size):
        chunk = data_tuples[start:start+batch_size]
        cursor.executemany(sql, chunk)
        inserted += cursor.rowcount
    return inserted

def main():
    ventas_csv = os.getenv("VENTAS_CSV", "/data/ventas.csv")
    compras_csv = os.getenv("COMPRAS_CSV", "/data/compras.csv")

    print("[extract] leyendo CSV...")
    ventas = pd.read_csv(ventas_csv)
    compras = pd.read_csv(compras_csv)

    ventas["__fila"] = ventas.index + 2  
    compras["__fila"] = compras.index + 2

    # Normalización de nombres esperados (por si vienen con espacios)
    ventas.columns = [c.strip() for c in ventas.columns]
    compras.columns = [c.strip() for c in compras.columns]

    # Transform: parse fechas dd/mm/yyyy
    ventas["Fecha_dt"] = pd.to_datetime(ventas["Fecha"], format="%d/%m/%Y", errors="coerce")
    compras["Fecha_dt"] = pd.to_datetime(compras["Fecha"], format="%d/%m/%Y", errors="coerce")

    # Conectar antes para poder registrar errores
    conn = connect_mysql()
    cur = conn.cursor()

    errores = []
    errores += collect_date_errors(
        ventas, "Fecha_dt", "Fecha",
        proceso="ventas", archivo=os.path.basename(ventas_csv),
        descripcion="Fecha inválida (formato esperado dd/mm/yyyy o año no numérico)"
    )
    errores += collect_date_errors(
        compras, "Fecha_dt", "Fecha",
        proceso="compras", archivo=os.path.basename(compras_csv),
        descripcion="Fecha inválida (formato esperado dd/mm/yyyy o año no numérico)"
    )

    n_err = insert_etl_errors(cur, errores)
    if n_err:
        conn.commit()
        print(f"[quality] errores de fecha registrados en etl_errores: {n_err}")

    # Eliminar filas con fecha inválida y continuar 
    ventas = ventas[ventas["Fecha_dt"].notna()].copy()
    compras = compras[compras["Fecha_dt"].notna()].copy()

    if ventas.empty:
        print("[warn] ventas quedó vacío luego de remover fechas inválidas.")
    if compras.empty:
        print("[warn] compras quedó vacío luego de remover fechas inválidas.")

    # --- Validación proveedores sin código ---
    prov_errs = collect_missing_code_errors(
        compras,
        code_col="CodProveedor",
        proceso="compras",
        archivo=os.path.basename(compras_csv),
        descripcion="CodProveedor vacío o nulo"
    )

    n_pe = insert_etl_errors(cur, prov_errs)
    if n_pe:
        conn.commit()
        print(f"[quality] errores CodProveedor registrados en etl_errores: {n_pe}")

    # Filtrar compras inválidas para que no rompan dim_proveedor ni fac_compras
    compras = compras[~(compras["CodProveedor"].isna() | (compras["CodProveedor"].astype(str).str.strip() == ""))].copy()

    print('Dim Fecha (unión de fechas únicas')
    # Dim Fecha (unión de fechas únicas)
    fechas = pd.concat([ventas[["Fecha_dt"]], compras[["Fecha_dt"]]], ignore_index=True).drop_duplicates()
    fechas["anio"] = fechas["Fecha_dt"].dt.year.astype(int)
    fechas["mes"] = fechas["Fecha_dt"].dt.month.astype(int)
    fechas["id_fecha"] = fechas["Fecha_dt"].apply(lambda d: int(d.strftime("%Y%m%d")))
    fechas["nombre_mes"] = fechas["mes"].map(MONTHS_ES)
    fechas["trimestre"] = fechas["mes"].apply(quarter_name)
    fechas["dia"] = fechas["Fecha_dt"].dt.weekday.map(DAYS_ES)
    fechas["fecha"] = fechas["Fecha_dt"].dt.date

    dim_fecha_rows = fechas[["id_fecha","anio","nombre_mes","trimestre","dia","mes","fecha"]].to_dict("records")

    print('Dim Producto')
    # Dim Producto (puede venir de ventas y compras)
    prod_cols = ["CodProducto","NombreProducto","MarcaProducto","Categoria"]
    dim_producto = pd.concat([ventas[prod_cols], compras[prod_cols]], ignore_index=True).drop_duplicates(subset=["CodProducto"])
    dim_producto_rows = dim_producto.to_dict("records")

    print('Dim Sucursal')
    # Dim Sucursal (puede venir de ventas y compras)
    suc_cols = ["CodSucursal","NombreSucursal","Region","Departamento"]
    dim_sucursal = pd.concat([ventas[suc_cols], compras[suc_cols]], ignore_index=True).drop_duplicates(subset=["CodSucursal"])
    dim_sucursal_rows = dim_sucursal.to_dict("records")

    print('Dim Cliente')
    # Dim Cliente (solo ventas)
    cli_cols = ["CodCliente","NombreCliente","TipoCliente"]
    dim_cliente = ventas[cli_cols].drop_duplicates(subset=["CodCliente"])
    dim_cliente_rows = dim_cliente.to_dict("records")

    print('Dim Vendedor')
    # Dim Vendedor (solo ventas)
    ven_cols = ["CodVendedor","NombreVendedor"]
    dim_vendedor = ventas[ven_cols].drop_duplicates(subset=["CodVendedor"])
    dim_vendedor_rows = dim_vendedor.to_dict("records")

    print('Dim Proveedor')
    # Dim Proveedor (solo compras)
    prov_cols = ["CodProveedor","NombreProveedor"]
    dim_proveedor = compras[prov_cols].drop_duplicates(subset=["CodProveedor"])
    dim_proveedor_rows = dim_proveedor.to_dict("records")

    # Facts
    ventas_fact = ventas.copy()
    ventas_fact["id_fecha"] = ventas_fact["Fecha_dt"].apply(lambda d: int(d.strftime("%Y%m%d")))
    ventas_fact_tuples = list(zip(
        ventas_fact["id_fecha"].astype(int),
        ventas_fact["CodProducto"].astype(str),
        ventas_fact["CodSucursal"].astype(str),
        ventas_fact["CodCliente"].astype(str),
        ventas_fact["CodVendedor"].astype(str),
        ventas_fact["Unidades"].astype(int),
        ventas_fact["PrecioUnitario"].astype(float).round(2),
    ))

    compras_fact = compras.copy()
    compras_fact["id_fecha"] = compras_fact["Fecha_dt"].apply(lambda d: int(d.strftime("%Y%m%d")))
    compras_fact_tuples = list(zip(
        compras_fact["id_fecha"].astype(int),
        compras_fact["CodProducto"].astype(str),
        compras_fact["CodSucursal"].astype(str),
        compras_fact["CodProveedor"].astype(str),
        compras_fact["Unidades"].astype(int),
        compras_fact["CostoUnitario"].astype(float).round(2),
    ))

    try:
        print("[load] dimensiones (upsert)...")
        upsert_dim(cur, "dim_fecha",     ["id_fecha"],     dim_fecha_rows,     update_cols=["anio","nombre_mes","trimestre","dia","mes","fecha"])
        upsert_dim(cur, "dim_producto",  ["CodProducto"],  dim_producto_rows)
        upsert_dim(cur, "dim_sucursal",  ["CodSucursal"],  dim_sucursal_rows)
        upsert_dim(cur, "dim_cliente",   ["CodCliente"],   dim_cliente_rows)
        upsert_dim(cur, "dim_vendedor",  ["CodVendedor"],  dim_vendedor_rows)
        upsert_dim(cur, "dim_proveedor", ["CodProveedor"], dim_proveedor_rows)

        conn.commit()

        # Hechos: para evitar duplicados en re-ejecuciones, limpiamos hechos antes de cargar
        # (si prefieres incremental, se agrega una llave natural y se hace upsert)
        print("[load] limpiando hechos...")
        cur.execute("DELETE FROM fac_ventas")
        cur.execute("DELETE FROM fac_compras")
        conn.commit()

        print("[load] hechos (insert)...")
        n1 = insert_fact(cur, "fac_ventas",
                         ["id_fecha","CodProducto","CodSucursal","CodCliente","CodVendedor","unidades","precioUnitario"],
                         ventas_fact_tuples)
        n2 = insert_fact(cur, "fac_compras",
                         ["id_fecha","CodProducto","CodSucursal","CodProveedor","unidades","costoUnitario"],
                         compras_fact_tuples)

        conn.commit()

        print(f"[done] fac_ventas insertadas={n1}, fac_compras insertadas={n2}")
        # mini-validaciones
        cur.execute("SELECT COUNT(*) FROM dim_fecha")
        print("[check] dim_fecha:", cur.fetchone()[0])
        cur.execute("SELECT COUNT(*) FROM dim_producto")
        print("[check] dim_producto:", cur.fetchone()[0])
        cur.execute("SELECT COUNT(*) FROM fac_ventas")
        print("[check] fac_ventas:", cur.fetchone()[0])
        cur.execute("SELECT COUNT(*) FROM fac_compras")
        print("[check] fac_compras:", cur.fetchone()[0])

    finally:
        cur.close()
        conn.close()

if __name__ == "__main__":
    main()
