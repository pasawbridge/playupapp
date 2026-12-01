FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY server.py market.py teamhub.py comms.py finance.py matchday.py development.py integration.py ecosystem.py community.py opportunities.py refinements.py security.py production.py encrypted_backup.py interface.py app-icon-192.png app-icon-512.png stage1-demo.html ./
RUN mkdir /data && useradd -u 10001 -m playup && chown -R playup:playup /data
USER playup
ENV PLAYUP_HOST=0.0.0.0 PLAYUP_DB=/data/playup-v2.sqlite3 PORT=8000 PYTHONUNBUFFERED=1
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/healthz', timeout=3)"
CMD ["python", "server.py"]
