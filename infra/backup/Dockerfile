FROM postgres:16-alpine

RUN apk add --no-cache bash coreutils findutils gzip tzdata aws-cli

COPY infra/backup/backup.sh /usr/local/bin/backup.sh
RUN chmod +x /usr/local/bin/backup.sh

USER postgres

ENTRYPOINT ["/usr/local/bin/backup.sh"]
