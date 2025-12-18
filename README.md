# ETL Python + MySQL (Docker Compose)

## Levantar todo
```bash
docker compose up --build
```

## Conectarte a MySQL
- Host: localhost
- Puerto: 3306
- DB: dw_bi
- Usuario: etl
- Password: etlpass
- Root password: root

## Probar con SQL
```sql
SELECT anio, trimestre, SUM(total_venta) AS ventas
FROM fac_ventas v
JOIN dim_fecha f ON f.id_fecha = v.id_fecha
GROUP BY anio, trimestre
ORDER BY anio, trimestre;
```
