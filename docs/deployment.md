# Deployment (not yet performed or verified)
Linux server with Python 3.10+, MySQL 8 and nginx.

1. Set up the app as in the README. Keep COOKIE_SECURE=1 and restrict .env (chmod 600).
2. `pip install gunicorn`, then run `gunicorn -b 127.0.0.1:8000 -w 2 run:app` as a systemd service under a non-root user. Do not use `python run.py` in production.
3. DNS: create an A record for your domain pointing to the server's public IP.
4. nginx: a server block with `server_name your.domain;`, `client_max_body_size 10m;` and `location / { proxy_pass http://127.0.0.1:8000; proxy_set_header Host $host; proxy_read_timeout 300s; }`
5. HTTPS: `sudo certbot --nginx -d your.domain` and choose the HTTP to HTTPS redirect.
6. Open only ports 22, 80 and 443. Never expose MySQL.
7. Back up the database and test a restore. Verify the padlock, sign-in and an export on the live domain.

Never put the dataset, .env or trained model files in a public repository.
