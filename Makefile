.DEFAULT_GOAL := help

.PHONY: help run up build down ps test verify model charts clean

help:
	@printf '%s\n' \
	  'make run    Construye y ejecuta el proyecto en primer plano' \
	  'make up     Construye y arranca el proyecto en segundo plano' \
	  'make build  Construye las imágenes' \
	  'make down   Detiene los contenedores' \
	  'make test   Ejecuta las pruebas dentro de Docker' \
	  'make verify Verifica el despliegue en ejecución' \
	  'make model  Regenera el modelo glTF' \
	  'make charts Regenera las gráficas de resultados' \
	  'make clean  Elimina cachés locales de Python'

run:
	docker compose up --build

up:
	docker compose up --build -d

build:
	docker compose build

down:
	docker compose down

test:
	docker run --rm -v "$(CURDIR):/project" -w /project -e PYTHONDONTWRITEBYTECODE=1 proyecto-app python -m unittest discover -s tests -v

verify:
	PYTHONDONTWRITEBYTECODE=1 python3 tools/verify_deployment.py

model:
	PYTHONDONTWRITEBYTECODE=1 python3 tools/generate_gltf.py

charts:
	docker run --rm --user "$$(id -u):$$(id -g)" -e HOME=/tmp -v "$(CURDIR):/project" -w /project proyecto-app sh -c 'pip install --user --no-cache-dir matplotlib==3.9.4 && python tools/generate_presentation_charts.py'

clean:
	find . -type d -name __pycache__ -prune -exec rm -rf {} +
	find . -type f \( -name '*.pyc' -o -name '*.pyo' \) -delete
	find . -type d -name .pytest_cache -prune -exec rm -rf {} +
