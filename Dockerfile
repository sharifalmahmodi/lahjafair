FROM python:3.12-slim
WORKDIR /app
COPY . /app
RUN pip install --no-cache-dir .
ENV LAHJAFAIR_DB=/data/lahjafair.db
VOLUME ["/data"]
EXPOSE 8765
CMD ["lahjafair", "serve", "--host", "0.0.0.0", "--port", "8765"]
