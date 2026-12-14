FROM python:3.12-slim-bookworm
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
ADD --checksum=sha256:c57badf459aa6e65cc036b3862d0502a63f9a22546407ffcb0e64f85f816bb28 https://registry.npmjs.org/swagger-ui-dist/-/swagger-ui-dist-5.17.14.tgz /tmp/swagger.tgz
RUN mkdir swagger && tar -xzf /tmp/swagger.tgz -C swagger --strip-components=1 \
    package/swagger-ui-bundle.js package/swagger-ui.css package/favicon-32x32.png \
    && rm /tmp/swagger.tgz
COPY app ./app
COPY app/infraestructura/configuracion.py scripts/demo.py ./
CMD ["opentelemetry-instrument", "uvicorn", "app.presentacion.api:app", "--host", "0.0.0.0", "--port", "8000"]
