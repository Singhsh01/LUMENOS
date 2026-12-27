FROM python:3.12-slim
WORKDIR /app
COPY . .
# Editable, because the CLI reads the migrations next to the package.
RUN pip install --no-cache-dir -e . && useradd --system lumenos && mkdir /data && chown lumenos /data
USER lumenos
EXPOSE 8400
CMD ["lumenos", "serve", "--host", "0.0.0.0"]
