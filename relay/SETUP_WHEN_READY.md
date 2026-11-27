# Direct orders - setup when the static-IP server is bought (about 15 minutes)
Already built and tested (mock Upstox): phone app LIVE mode, editable price / target / stop, server places the entry, then the target
(LIMIT) and stop (SL) after the fill, cancels the other when one hits, edit target/stop later, cancel entry, daily limits, PIN + "LIVE".

1. Buy: AWS Lightsail, Mumbai, Ubuntu 24.04, $5 plan, name hti-relay. Networking: attach a static IP; IPv4 firewall: allow HTTPS 443.
2. Lightsail -> Connect using SSH (browser) -> paste:
   git clone https://github.com/appmessanging-cmyk/harsh-trading-intelligence /tmp/hti 2>/dev/null || true
   (private repo: instead ask Claude for the one-paste install command with the files inlined)
   sudo bash /tmp/hti/relay/install.sh
   It prints: static IP, RELAY_URL, RELAY_KEY.
3. Upstox developer app -> add the static IP (Upstox: static IP can change once a week).
4. Cloudflare -> Workers & Pages -> hti -> Settings -> Variables and Secrets -> add secrets RELAY_URL and RELAY_KEY.
5. Phone app -> Settings -> type LIVE + PIN -> first test with 1 lot at a far-away limit price, then cancel it from the Orders tab.
Kotak Neo direct orders: next step after Upstox works (needs the Kotak scrip-master symbol and static IP registration in Kotak).
