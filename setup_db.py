"""One-step setup: creates the database, its user, the tables, .env and your login. Safe to run again."""
import getpass, re, secrets
from pathlib import Path
import pymysql
from werkzeug.security import generate_password_hash

ROOT = Path(__file__).parent

def main():
    admin = input("MySQL administrator username [root]: ").strip() or "root"
    try:
        conn = pymysql.connect(host="127.0.0.1", user=admin, password=getpass.getpass("MySQL password: "), autocommit=True)
    except pymysql.MySQLError as e:
        raise SystemExit(f"Could not connect: {e}\nCheck that the MySQL service is running and the password is right.")
    password = secrets.token_urlsafe(18)
    with conn.cursor() as c:
        c.execute("CREATE DATABASE IF NOT EXISTS etd CHARACTER SET utf8mb4")
        for host in ("localhost", "127.0.0.1"):
            c.execute(f"CREATE USER IF NOT EXISTS 'etd_app'@'{host}' IDENTIFIED BY %s", (password,))
            c.execute(f"ALTER USER 'etd_app'@'{host}' IDENTIFIED BY %s", (password,))
            c.execute(f"GRANT ALL ON etd.* TO 'etd_app'@'{host}'")
        c.execute("USE etd")
        schema = (ROOT / "database" / "schema.sql").read_text()
        for statement in schema.replace("CREATE TABLE ", "CREATE TABLE IF NOT EXISTS ").split(";"):
            if statement.strip():
                c.execute(statement)
        c.execute("ALTER TABLE consumers MODIFY meter_id VARCHAR(32) NULL")  # upgrades early versions
        print("Database and tables are ready.")

        env = ROOT / ".env"
        text = env.read_text() if env.exists() else (ROOT / ".env.example").read_text()
        values = dict(DB_HOST="127.0.0.1", DB_USER="etd_app", DB_PASSWORD=password, DB_NAME="etd")
        if not env.exists():
            values["SECRET_KEY"] = secrets.token_hex(32)
        for key, value in values.items():
            text, n = re.subn(rf"(?m)^{key}=.*$", f"{key}={value}", text)
            if not n:
                text += f"\n{key}={value}\n"
        env.write_text(text)
        print(".env written.")

        name = input("Choose a portal username: ").strip()
        while True:
            pw = getpass.getpass("Choose a portal password (10+ characters): ")
            if len(pw) >= 10:
                break
            print("Too short.")
        c.execute("INSERT INTO admin(username,password_hash,role) VALUES(%s,%s,'admin') "
                  "ON DUPLICATE KEY UPDATE password_hash=VALUES(password_hash)", (name, generate_password_hash(pw)))
    print("Done. Start the app with: python run.py")

if __name__ == "__main__":
    main()
