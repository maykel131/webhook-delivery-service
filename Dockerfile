FROM python:3.13-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
COPY requirements.txt requirements-dev.txt ./
# Dev tools are included so the tests can run inside the container.
RUN pip install --no-cache-dir -r requirements-dev.txt
COPY . .
RUN useradd --create-home app
USER app
CMD ["gunicorn", "config.wsgi", "--bind", "0.0.0.0:8000", "--workers", "2"]
