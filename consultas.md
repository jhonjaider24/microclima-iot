# Consultas sobre InfluxDB

En <http://localhost:8086>: **Data Explorer → Script Editor**, pegar una consulta y pulsar **Submit**.
Para verla como tabla, elegir **Table** o activar **View Raw Data**. Las horas de InfluxDB se
guardan en UTC (Colombia es UTC−5).

## 1. Últimas 20 lecturas

```flux
from(bucket: "microclima")
  |> range(start: -1h)
  |> filter(fn: (r) => r._measurement == "microclima" and r.dispositivo == "nodo01")
  |> filter(fn: (r) => r._field == "temperatura" or r._field == "humedad" or r._field == "luz")
  |> pivot(rowKey: ["_time"], columnKey: ["_field"], valueColumn: "_value")
  |> group()
  |> sort(columns: ["_time"], desc: true)
  |> limit(n: 20)
  |> keep(columns: ["_time", "temperatura", "humedad", "luz"])
```

## 2. Promedio por hora

```flux
from(bucket: "microclima")
  |> range(start: -24h)
  |> filter(fn: (r) => r._measurement == "microclima" and r.dispositivo == "nodo01")
  |> filter(fn: (r) => r._field == "temperatura" or r._field == "humedad")
  |> aggregateWindow(every: 1h, fn: mean, createEmpty: false, timeSrc: "_start")
  |> pivot(rowKey: ["_time"], columnKey: ["_field"], valueColumn: "_value")
  |> group()
  |> keep(columns: ["_time", "temperatura", "humedad"])
```

## 3. Lecturas marcadas como anomalía

```flux
from(bucket: "microclima")
  |> range(start: -24h)
  |> filter(fn: (r) => r._measurement == "microclima" and r.dispositivo == "nodo01")
  |> pivot(rowKey: ["_time"], columnKey: ["_field"], valueColumn: "_value")
  |> filter(fn: (r) => exists r.anomalia and r.anomalia == 1)
  |> group()
  |> sort(columns: ["_time"], desc: true)
  |> keep(columns: ["_time", "temperatura", "humedad", "z_temperatura", "z_humedad"])
```

## 4. Cantidad de lecturas guardadas

```flux
from(bucket: "microclima")
  |> range(start: -7d)
  |> filter(fn: (r) => r._measurement == "microclima" and r.dispositivo == "nodo01")
  |> filter(fn: (r) => r._field == "temperatura")
  |> count()
```

## 5. Conexiones y desconexiones del nodo

```flux
from(bucket: "microclima")
  |> range(start: -24h)
  |> filter(fn: (r) => r._measurement == "estado_nodo" and r.dispositivo == "nodo01")
  |> sort(columns: ["_time"], desc: true)
```
