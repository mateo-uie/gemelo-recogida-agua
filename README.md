# Gemelo Recogida Agua

Gemelo digital de un sistema de recogida de agua pluvial. Simula el depósito, predice su nivel y decide si conviene regar, esperar o conservar agua.

![Maqueta 3D del sistema](docs/modelo_3d.png)

## Ejecutar

Requisito: Docker con Docker Compose.

```bash
make run
```

También puede utilizarse:

```bash
docker compose up --build
```

Abrir <http://localhost:8000>.

El dashboard permite acelerar el tiempo, simular lluvia, tormenta, sequía o demanda y alternar entre control supervisado y automático. Cuando el depósito no cubre el riego, el agua de red aporta únicamente el déficit.

## Detener

```bash
make down
```

Para eliminar también el histórico:

```bash
docker compose down -v
```

## Comprobar y regenerar resultados

```bash
make test
make verify
python3 analysis.py
make charts
```

`make verify` requiere que el sistema esté en ejecución. Los resultados se guardan en `data/results/`.

Consulta todos los comandos disponibles con `make help`.
