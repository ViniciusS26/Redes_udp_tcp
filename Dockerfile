FROM ubuntu:22.04
LABEL maintainer="Vinicius da Silva Nunes <20219027928@ufpi.edu.br>"
ENV DEBIAN_FRONTEND=noninteractive

RUN apt-get update && apt-get install -y --no-install-recommends \
        python3 python3-pip iproute2 tcpdump \
        iputils-ping net-tools \
    && rm -rf /var/lib/apt/lists/*

RUN pip3 install --no-cache-dir pandas matplotlib

WORKDIR /app
COPY . /app/
RUN mkdir -p logs graficos pcap

EXPOSE 5001/tcp 5002/udp
CMD ["bash"]
