import os
from flask import Flask
from werkzeug.middleware.proxy_fix import ProxyFix
from config import Config
from database.db import close_db, init_db
from database.seed import seed_database
from routes.admin_api import admin_api_bp
from routes.auth import auth_bp
from routes.pages import pages_bp
from routes.student_api import student_api_bp


def create_app(test_config=None):
    app = Flask(__name__, template_folder="templates", static_folder="static")
    app.config.from_object(Config)
    if test_config:
        app.config.update(test_config)
        if "SQLITE_PATH" in test_config:
            Config.SQLITE_PATH = test_config["SQLITE_PATH"]

    if app.config.get("IS_PRODUCTION"):
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)
    db_dir = os.path.dirname(os.path.abspath(Config.SQLITE_PATH))
    if db_dir:
        os.makedirs(db_dir, exist_ok=True)

    init_db()
    seed_database()

    app.teardown_appcontext(close_db)

    app.register_blueprint(pages_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(student_api_bp)
    app.register_blueprint(admin_api_bp)

    return app


# WSGI entry point for Gunicorn: `gunicorn app:app`
app = create_app()


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    debug_mode = os.environ.get("FLASK_DEBUG", "0") == "1" and not app.config.get("IS_PRODUCTION")
    app.run(host="0.0.0.0", port=port, debug=debug_mode)
