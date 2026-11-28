# Stateless API image. Pin the base image by digest before production use.
FROM python:3.12-slim AS build
WORKDIR /src
COPY pyproject.toml README.md LICENSE NOTICE ./
COPY src ./src
RUN pip install --no-cache-dir build && python -m build --wheel --outdir /dist

FROM python:3.12-slim
RUN useradd --create-home --uid 10001 seamwise
COPY --from=build /dist/*.whl /tmp/
RUN pip install --no-cache-dir /tmp/*.whl "fastapi>=0.110" "uvicorn>=0.29" "cryptography>=42" "PyJWT>=2.8" && rm /tmp/*.whl \
    && seamwise ruleset --require-canonical
USER 10001
EXPOSE 8000
HEALTHCHECK CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/healthz', timeout=3)"
CMD ["uvicorn", "--factory", "seamwise.api:create_app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers"]
