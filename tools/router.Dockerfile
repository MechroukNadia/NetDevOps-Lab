FROM quay.io/frrouting/frr:10.7.1
RUN apk add --no-cache nftables openssh-server openssh-keygen \
    && adduser -D -s /bin/sh observer \
    && addgroup observer frrvty \
    && adduser -D -s /bin/sh automation \
    && addgroup automation frrvty \
    && printf 'observer:*\nautomation:*\n' | chpasswd -e
COPY r1.nft r2.nft sshd_config start-router.sh automation-cli.sh /opt/netdevops/
CMD ["/bin/sh", "/opt/netdevops/start-router.sh"]
