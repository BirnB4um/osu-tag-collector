FROM python:3.12-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
    tzdata \
    && rm -rf /var/lib/apt/lists/*

ENV TZ=Europe/Berlin

RUN mkdir -p /opt/osu_scraper/data
WORKDIR /opt/osu_scraper

RUN python -m pip install --upgrade pip \
&& python -m pip install --no-cache-dir ossapi


COPY src /opt/osu_scraper/src
COPY start.sh .
RUN chmod 755 start.sh

ENTRYPOINT ["./start.sh"]
