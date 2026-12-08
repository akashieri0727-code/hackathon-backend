from api.database import build_database_url


def set_mysql_env(monkeypatch, host, password):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("MYSQL_USER", "uttc")
    monkeypatch.setenv("MYSQL_PWD", password)
    monkeypatch.setenv("MYSQL_HOST", host)
    monkeypatch.setenv("MYSQL_DATABASE", "hackathon")


def test_cloud_sql_socket_keeps_symbols_in_password(monkeypatch):
    # 生成したパスワードに入りやすい記号と、貼り付けで紛れた改行
    set_mysql_env(monkeypatch, "/cloudsql/proj:us-central1:uttc", "a+b%c@d/e:f g\n")
    url = build_database_url()
    assert url.password == "a+b%c@d/e:f g"
    assert url.host is None
    assert url.query["unix_socket"] == "/cloudsql/proj:us-central1:uttc"


def test_tcp_host_and_port(monkeypatch):
    set_mysql_env(monkeypatch, "db:3306", "localpass")
    url = build_database_url()
    assert (url.host, url.port, url.database) == ("db", 3306, "hackathon")
